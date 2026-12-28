from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.attribution.engine import attribute_wallet_to_vasps
from app.blockchain.registry import get_adapter_registry
from app.core.database import get_db
from pydantic import BaseModel, Field
from app.core.permissions import UserRole, assert_case_access, require_roles
from app.cross_chain.engine import analyze_cross_chain_correlations
from app.cross_chain.live_bridge import correlate_live_bridge_tx, persist_bridge_correlations
from app.evidence.audit import append_audit_event
from app.graph_engine.engine import neo4j_status, trace_fund_flow
from app.graph_engine.live_tracer import run_recursive_live_crawl
from app.graph_engine.neo4j_sync import sync_transactions_to_neo4j
from app.intelligence.correlation import discover_cross_complaint_links, serialize_links_for_user
from app.models.entities import (
    AttributionFinding,
    CrossComplaintLink,
    User,
    VASP,
    VASPAddressLabel,
    Wallet,
)
from app.schemas import (
    CorrelationReviewRequest,
    LiveCrawlRequest,
    TraceRequest,
    VASPAttributeRequest,
    VASPLabelCreateRequest,
    VASPLabelUpdateRequest,
)

router = APIRouter(tags=["Graph, VASP, Cross-Chain & Correlations"])


@router.post("/tracing/graph")
def trace_graph(body: TraceRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    result = trace_fund_flow(
        db=db,
        start_address=body.address.strip(),
        network=body.network.strip().lower(),
        direction=body.direction,
        algorithm=body.algorithm,
        max_depth=body.max_depth,
        max_nodes=body.max_nodes,
        asset=body.asset,
        min_amount=body.min_amount,
    )
    append_audit_event(
        db, action="FUND_FLOW_TRACED", actor_id=user.id, actor_email=user.email,
        resource_type="graph", resource_id=body.address,
        event_data={"network": body.network, "algorithm": body.algorithm, "depth": body.max_depth, "nodes": result["metrics"]["nodes"]},
        commit=True,
    )
    result["graph_engine"] = neo4j_status()
    return result


@router.post("/tracing/live-crawl")
async def trace_live_crawl(body: LiveCrawlRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    res = await run_recursive_live_crawl(
        db=db,
        start_address=body.address.strip(),
        network=body.network.strip().lower(),
        case_id=body.case_id,
        direction=body.direction,
        max_depth=body.max_depth,
        max_wallets=body.max_wallets,
        tx_limit_per_wallet=body.tx_limit_per_wallet,
        prefer_live=body.prefer_live,
    )
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Live crawl failed."))
    append_audit_event(
        db, action="MULTI_HOP_LIVE_CRAWL", actor_id=user.id, actor_email=user.email,
        case_id=body.case_id, resource_type="graph", resource_id=res["start_address"],
        event_data=res["crawl_summary"], commit=True,
    )
    return res


@router.post("/graph/sync-neo4j")
def sync_neo4j(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR])
    result = sync_transactions_to_neo4j(db)
    append_audit_event(
        db, action="NEO4J_GRAPH_SYNC", actor_id=user.id, actor_email=user.email,
        resource_type="graph", resource_id="neo4j",
        event_data={"synced": result.get("synced"), "engine": result.get("engine")},
        commit=True,
    )
    return result


@router.get("/graph/status")
def graph_status(_user: User = Depends(get_current_user)):
    return neo4j_status()


@router.post("/vasp/attribute")
def run_vasp_attribution(body: VASPAttributeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = None
    if body.wallet_id:
        wallet = db.query(Wallet).filter(Wallet.id == body.wallet_id).first()
    elif body.address and body.network:
        norm = body.address.lower() if body.network.lower() in ("ethereum", "sepolia", "bsc", "polygon") else body.address
        wallet = db.query(Wallet).filter(Wallet.network == body.network.lower(), Wallet.canonical_address == norm).first()
    if not wallet:
        raise HTTPException(status_code=404, detail="Wallet not found in database. Analyze it first.")
    res = attribute_wallet_to_vasps(db, wallet, case_id=body.case_id, max_hops=body.max_hops, persist=True)
    append_audit_event(
        db, action="VASP_ATTRIBUTION_EXECUTED", actor_id=user.id, actor_email=user.email,
        case_id=body.case_id or wallet.case_id, resource_type="wallet", resource_id=wallet.address,
        event_data={"overall_status": res["overall_status"]}, commit=True,
    )
    return res


@router.post("/graph/sync-neo4j")
def sync_neo4j(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR])
    result = sync_transactions_to_neo4j(db)
    append_audit_event(
        db, action="NEO4J_GRAPH_SYNC", actor_id=user.id, actor_email=user.email,
        resource_type="graph", resource_id="neo4j",
        event_data={"synced": result.get("synced"), "engine": result.get("engine")},
        commit=True,
    )
    return result


@router.get("/vasp/labels")
def list_vasp_labels(
    network: str | None = Query(default=None),
    status: str | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(VASPAddressLabel)
    if network:
        q = q.filter(VASPAddressLabel.network == network.lower())
    if status:
        q = q.filter(VASPAddressLabel.verification_status == status.upper())
    labels = q.order_by(VASPAddressLabel.last_verified_at.desc()).all()
    return {
        "labels": [
            {
                "id": l.id,
                "vasp_id": l.vasp_id,
                "vasp_name": l.vasp.name if l.vasp else "Unknown",
                "vasp_category": l.vasp.category if l.vasp else "Unknown",
                "fiu_ind_status": l.vasp.fiu_ind_status if l.vasp else None,
                "wallet_address": l.wallet_address,
                "network": l.network,
                "address_type": l.address_type,
                "source": l.source,
                "source_reference": l.source_reference,
                "verification_status": l.verification_status,
                "confidence_basis": l.confidence_basis,
                "data_provenance": l.data_provenance,
                "collected_at": l.collected_at.isoformat() if l.collected_at else None,
                "last_verified_at": l.last_verified_at.isoformat() if l.last_verified_at else None,
                "notes": l.notes,
                "revision_history": l.revision_history or [],
            }
            for l in labels
        ]
    }


@router.get("/vasp/findings")
def list_vasp_findings(case_id: int | None = Query(default=None), _user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(AttributionFinding)
    if case_id is not None:
        q = q.filter(AttributionFinding.case_id == case_id)
    rows = q.order_by(AttributionFinding.created_at.desc()).all()
    vasp_map = {v.id: v for v in db.query(VASP).all()}
    wallet_map = {w.id: w for w in db.query(Wallet).all()}
    return {
        "findings": [
            {
                "id": f.id,
                "case_id": f.case_id,
                "wallet_address": wallet_map[f.wallet_id].address if f.wallet_id in wallet_map else None,
                "wallet_network": wallet_map[f.wallet_id].network if f.wallet_id in wallet_map else None,
                "vasp_name": vasp_map[f.vasp_id].name if f.vasp_id in vasp_map else "Unknown",
                "vasp_category": vasp_map[f.vasp_id].category if f.vasp_id in vasp_map else None,
                "transaction_hash": f.transaction_hash,
                "hop_distance": f.hop_distance,
                "attribution_status": f.attribution_status,
                "explanation": f.explanation,
                "supporting_evidence": f.supporting_evidence,
                "limitations": f.limitations,
                "data_provenance": f.data_provenance,
                "created_at": f.created_at.isoformat(),
            }
            for f in rows
        ]
    }


@router.post("/vasp/labels")
def create_vasp_label(body: VASPLabelCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    vres = get_adapter_registry().get(body.network).validate_address(body.wallet_address)
    if not vres.valid:
        raise HTTPException(status_code=400, detail=vres.reason)

    vasp = db.query(VASP).filter(VASP.name == body.vasp_name.strip()).first()
    if not vasp:
        vasp = VASP(name=body.vasp_name.strip(), category=body.category, description="Investigator-added intelligence entity.")
        db.add(vasp)
        db.flush()

    existing = db.query(VASPAddressLabel).filter(
        VASPAddressLabel.network == body.network.lower(),
        VASPAddressLabel.canonical_address == vres.canonical_address,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Address label already exists for this network.")

    lbl = VASPAddressLabel(
        vasp_id=vasp.id,
        wallet_address=vres.address,
        canonical_address=vres.canonical_address,
        network=body.network.lower(),
        address_type=body.address_type,
        source=body.source,
        source_reference=body.source_reference,
        verification_status=body.verification_status.upper(),
        confidence_basis=body.confidence_basis,
        data_provenance="INVESTIGATOR_VERIFIED",
        reviewed_by=user.id,
        notes=body.notes,
        revision_history=[{"action": "created", "by": user.email, "at": datetime.now(timezone.utc).isoformat(), "status": body.verification_status.upper()}],
    )
    db.add(lbl)
    db.flush()
    append_audit_event(
        db, action="VASP_LABEL_CREATED", actor_id=user.id, actor_email=user.email,
        resource_type="vasp_label", resource_id=str(lbl.id),
        event_data={"vasp": vasp.name, "address": vres.address, "status": lbl.verification_status}, commit=True,
    )
    return {"id": lbl.id, "vasp_name": vasp.name, "wallet_address": lbl.wallet_address, "verification_status": lbl.verification_status}


@router.patch("/vasp/labels/{label_id}")
def update_vasp_label(label_id: int, body: VASPLabelUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    lbl = db.query(VASPAddressLabel).filter(VASPAddressLabel.id == label_id).first()
    if not lbl:
        raise HTTPException(status_code=404, detail="VASP label not found.")
    history = list(lbl.revision_history or [])
    if body.verification_status:
        lbl.verification_status = body.verification_status.upper()
    if body.confidence_basis is not None:
        lbl.confidence_basis = body.confidence_basis
    if body.notes is not None:
        lbl.notes = body.notes
    if body.source_reference is not None:
        lbl.source_reference = body.source_reference
    lbl.last_verified_at = datetime.now(timezone.utc)
    lbl.reviewed_by = user.id
    history.append({"action": "updated", "by": user.email, "at": lbl.last_verified_at.isoformat(), "status": lbl.verification_status})
    lbl.revision_history = history
    append_audit_event(
        db, action="VASP_LABEL_UPDATED", actor_id=user.id, actor_email=user.email,
        resource_type="vasp_label", resource_id=str(lbl.id),
        event_data={"status": lbl.verification_status}, commit=True,
    )
    return {"id": lbl.id, "verification_status": lbl.verification_status, "revision_history": lbl.revision_history}


@router.get("/cross-chain")
def get_cross_chain(
    case_id: int | None = Query(default=None),
    address: str | None = Query(default=None),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return analyze_cross_chain_correlations(db, case_id=case_id, address=address)


class LiveBridgeLookupRequest(BaseModel):
    tx_hash: str = Field(..., min_length=16, max_length=128)
    case_id: int | None = None


@router.post("/cross-chain/correlate-live")
async def correlate_bridge_live(
    body: LiveBridgeLookupRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    if body.case_id is not None:
        assert_case_access(db, user, body.case_id, write=True)

    res = await correlate_live_bridge_tx(body.tx_hash)
    persisted_count = 0
    if res["matches"]:
        rows = persist_bridge_correlations(db, res["matches"], case_id=body.case_id)
        persisted_count = len(rows)
        db.commit()

    append_audit_event(
        db,
        action="CROSS_CHAIN_LIVE_LOOKUP",
        actor_id=user.id,
        actor_email=user.email,
        case_id=body.case_id,
        resource_type="cross_chain",
        resource_id=body.tx_hash.strip(),
        event_data={"status": res["status"], "matches": len(res["matches"]), "persisted": persisted_count},
        commit=True,
    )
    return {
        "found": res["found"],
        "status": res["status"],
        "tx_hash": res["tx_hash"],
        "persisted_count": persisted_count,
        "providers_checked": res["providers_checked"],
        "errors": res["errors"],
        "matches": [
            {
                **m,
                "source_timestamp": m["source_timestamp"].isoformat() if m["source_timestamp"] else None,
                "destination_timestamp": m["destination_timestamp"].isoformat() if m["destination_timestamp"] else None,
            }
            for m in res["matches"]
        ],
    }


@router.post("/correlations/analyze")
def run_correlations(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    links = discover_cross_complaint_links(db)
    append_audit_event(
        db, action="CROSS_COMPLAINT_SCAN_RUN", actor_id=user.id, actor_email=user.email,
        event_data={"links_evaluated": len(links)}, commit=True,
    )
    return {"correlations": serialize_links_for_user(db, user, links)}


@router.get("/correlations")
def list_correlations(case_id: int | None = Query(default=None), user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(CrossComplaintLink)
    if case_id is not None:
        q = q.filter((CrossComplaintLink.source_case_id == case_id) | (CrossComplaintLink.target_case_id == case_id))
    links = q.order_by(CrossComplaintLink.created_at.desc()).all()
    return {"correlations": serialize_links_for_user(db, user, links)}


@router.post("/correlations/{link_id}/review")
def review_correlation(link_id: int, body: CorrelationReviewRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR])
    lnk = db.query(CrossComplaintLink).filter(CrossComplaintLink.id == link_id).first()
    if not lnk:
        raise HTTPException(status_code=404, detail="Correlation link not found.")
    if body.verification_status.upper() not in ("CONFIRMED", "DISMISSED", "PENDING_REVIEW"):
        raise HTTPException(status_code=400, detail="Invalid status.")
    lnk.verification_status = body.verification_status.upper()
    lnk.reviewed_by = user.id
    lnk.reviewed_at = datetime.now(timezone.utc)
    append_audit_event(
        db, action="CROSS_COMPLAINT_LINK_REVIEWED", actor_id=user.id, actor_email=user.email,
        case_id=lnk.source_case_id, resource_type="correlation", resource_id=str(lnk.id),
        event_data={"status": lnk.verification_status}, commit=True,
    )
    return {"id": lnk.id, "verification_status": lnk.verification_status}
