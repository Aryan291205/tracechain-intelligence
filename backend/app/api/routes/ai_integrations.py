import uuid
from datetime import datetime, timezone
from typing import Optional

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.attribution.engine import attribute_wallet_to_vasps
from app.blockchain.base_adapter import FetchStatus
from app.blockchain.registry import (
    get_adapter_registry,
    persist_normalized_transactions,
    recalculate_wallet_profile,
)
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import UserRole, assert_case_access, require_roles
from app.evidence.audit import append_audit_event
from app.integrations.connectors import (
    create_sahyog_draft_package,
    get_connector_statuses_live,
    simulate_ncrp_sync,
)
from app.integrations.sahyog_client import SahyogAPIClient, verify_hmac_signature
from app.ml.anomaly import get_training_report, score_wallet_anomaly
from app.graph_engine.live_tracer import run_recursive_live_crawl
from app.models.entities import (
    CaseAssignment,
    DocumentChunk,
    IntegrationRecord,
    InvestigationCase,
    MLAssessment,
    User,
    Wallet,
)
from app.rag.service import list_document_modes, run_investigation_assistant
from app.schemas import AIQueryRequest, SahyogDraftRequest

router = APIRouter(tags=["AI, RAG & Government Integrations"])


@router.get("/ai/modes")
def ai_modes(_user: User = Depends(get_current_user)):
    return {"modes": list_document_modes()}


@router.post("/ai/assistant")
async def ai_assistant(body: AIQueryRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if body.case_id is not None:
        assert_case_access(db, user, body.case_id, write=False)
    result = await run_investigation_assistant(
        db, user, body.question, case_id=body.case_id,
        mode=body.mode, include_prompt_preview=body.include_prompt_preview,
    )
    append_audit_event(
        db, action="AI_ASSISTANT_QUERY", actor_id=user.id, actor_email=user.email,
        case_id=body.case_id, resource_type="ai",
        event_data={"engine": result["engine"], "mode": result["mode"], "citations": len(result["citations"])}, commit=True,
    )
    return result


@router.get("/ai/model-report")
def ai_model_report(_user: User = Depends(get_current_user)):
    return get_training_report()


@router.get("/ai/ml-assessments")
def list_ml_assessments(case_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    q = db.query(MLAssessment)
    if case_id is not None:
        assert_case_access(db, user, case_id, write=False)
        q = q.filter(MLAssessment.case_id == case_id)
    rows = q.order_by(MLAssessment.created_at.desc()).limit(50).all()
    wallet_map = {w.id: w for w in db.query(Wallet).all()}
    return {
        "assessments": [
            {
                "id": m.id,
                "wallet_address": wallet_map[m.wallet_id].address if m.wallet_id in wallet_map else None,
                "network": wallet_map[m.wallet_id].network if m.wallet_id in wallet_map else None,
                "case_id": m.case_id,
                "model_name": m.model_name,
                "model_version": m.model_version,
                "is_experimental": m.is_experimental,
                "anomaly_score": m.anomaly_score,
                "risk_tier": m.risk_tier,
                "decision_label": m.decision_label,
                "features": m.features,
                "feature_contributions": m.feature_contributions,
                "typologies_detected": m.typologies_detected,
                "limitations": m.limitations,
                "created_at": m.created_at.isoformat(),
            }
            for m in rows
        ]
    }


@router.get("/ai/documents")
def list_indexed_docs(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    chunks = db.query(DocumentChunk.document_id, DocumentChunk.document_title, DocumentChunk.access_scope, DocumentChunk.source_type, DocumentChunk.case_id).all()
    seen = {}
    for doc_id, title, scope, stype, cid in chunks:
        if doc_id not in seen:
            seen[doc_id] = {"document_id": doc_id, "title": title, "access_scope": scope, "source_type": stype, "case_id": cid, "chunks": 0}
        seen[doc_id]["chunks"] += 1
    return {"documents": list(seen.values())}


@router.get("/integrations/status")
async def integration_status(_user: User = Depends(get_current_user)):
    return {"connectors": await get_connector_statuses_live()}


@router.get("/integrations/history")
def integration_history(_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = db.query(IntegrationRecord).order_by(IntegrationRecord.retrieved_at.desc()).limit(50).all()
    return {
        "records": [
            {
                "id": r.id,
                "integration_type": r.integration_type,
                "case_id": r.case_id,
                "external_reference": r.external_reference,
                "direction": r.direction,
                "status": r.status,
                "mode": r.mode,
                "source": r.source,
                "payload": r.payload,
                "response_metadata": r.response_metadata,
                "approved_at": r.approved_at.isoformat() if r.approved_at else None,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/integrations/ncrp/sync")
def sync_ncrp(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR])
    rec = simulate_ncrp_sync(db, user)
    append_audit_event(
        db, action="INTEGRATION_NCRP_SYNC_DEMO", actor_id=user.id, actor_email=user.email,
        resource_type="integration", resource_id=rec.external_reference,
        event_data={"mode": rec.mode}, commit=True,
    )
    return {"record_id": rec.id, "external_reference": rec.external_reference, "status": rec.status, "mode": rec.mode, "response": rec.response_metadata}


@router.post("/integrations/sahyog/draft")
def draft_sahyog_notice(body: SahyogDraftRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR])
    case = assert_case_access(db, user, body.case_id, write=True)
    rec = create_sahyog_draft_package(
        db, user, case, body.intermediary_name, body.notice_summary, body.content_urls
    )
    append_audit_event(
        db, action="INTEGRATION_SAHYOG_DRAFT_CREATED", actor_id=user.id, actor_email=user.email,
        case_id=case.id, resource_type="integration", resource_id=rec.external_reference,
        event_data={"intermediary": body.intermediary_name, "auto_submitted": False}, commit=True,
    )
    return {
        "record_id": rec.id,
        "external_reference": rec.external_reference,
        "status": rec.status,
        "mode": rec.mode,
        "payload": rec.payload,
        "response_metadata": rec.response_metadata,
    }


@router.post("/integrations/sahyog/{record_id}/approve")
async def approve_sahyog_draft(record_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR])
    rec = db.query(IntegrationRecord).filter(IntegrationRecord.id == record_id, IntegrationRecord.integration_type == "sahyog").first()
    if not rec:
        raise HTTPException(status_code=404, detail="SAHYOG draft record not found.")

    client = SahyogAPIClient()
    dispatch_payload = {
        **(rec.payload or {}),
        "tracechain_ref": rec.external_reference,
        "approved_by": user.email,
        "approved_at": datetime.now(timezone.utc).isoformat(),
    }
    dispatch_res = await client.submit_approved_disclosure_request(
        dispatch_payload,
        idempotency_key=f"disclosure-{rec.id}-{rec.external_reference}",
    )

    rec.approved_by = user.id
    rec.approved_at = datetime.now(timezone.utc)
    meta = dict(rec.response_metadata or {})
    meta["approved_by"] = user.email

    if dispatch_res["ok"]:
        ticket = (dispatch_res["data"] or {}).get("ticket", {})
        rec.status = "DISPATCHED_SANDBOX" if client.mode != "live" else "DISPATCHED_LIVE"
        rec.mode = "LIVE_HTTP_SANDBOX" if client.mode != "live" else "LIVE_PRODUCTION"
        meta["sahyog_ticket_id"] = ticket.get("ticket_id")
        meta["http_status"] = dispatch_res["http_status"]
        meta["gateway_status"] = ticket.get("status")
        meta["notice"] = (
            f"Dispatched over HMAC-SHA256 signed HTTP to {client.base_url} "
            f"(Ticket: {ticket.get('ticket_id')})."
        )
    else:
        rec.status = "APPROVED_PENDING_DISPATCH"
        meta["dispatch_error"] = dispatch_res.get("error")
        meta["notice"] = (
            f"Approved by officer, but SAHYOG Gateway ({client.base_url}) was unreachable: {dispatch_res.get('error')}. "
            f"Start sahyog_sandbox_server.py on port 8100 or configure official endpoint."
        )

    rec.response_metadata = meta
    append_audit_event(
        db, action="INTEGRATION_SAHYOG_DISPATCHED", actor_id=user.id, actor_email=user.email,
        case_id=rec.case_id, resource_type="integration", resource_id=rec.external_reference,
        event_data={"status": rec.status, "ticket_id": meta.get("sahyog_ticket_id"), "http_ok": dispatch_res["ok"]},
        commit=True,
    )
    return {
        "id": rec.id,
        "status": rec.status,
        "mode": rec.mode,
        "sahyog_ticket_id": meta.get("sahyog_ticket_id"),
        "http_dispatched": dispatch_res["ok"],
        "response_metadata": meta,
        "approved_at": rec.approved_at.isoformat(),
    }


@router.post("/integrations/sahyog/webhook/report-wallet")
async def sahyog_inbound_wallet_webhook(
    request: Request,
    x_sahyog_timestamp: Optional[str] = Header(default=None),
    x_sahyog_signature: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    """REAL HMAC-SHA256 authenticated inbound webhook for PS 26182.

    When SAHYOG pushes a suspect wallet, TRACECHAIN automatically:
    validate -> fetch live blockchain txs -> trace nearest VASP -> ML score -> audit -> signed HTTP callback.
    """
    settings = get_settings()
    raw_body = await request.body()
    if not verify_hmac_signature(settings.SAHYOG_WEBHOOK_SECRET, x_sahyog_timestamp or "", raw_body, x_sahyog_signature or ""):
        append_audit_event(db, action="SAHYOG_WEBHOOK_REJECTED", actor_email="sahyog-webhook", event_data={"reason": "invalid_hmac"}, commit=True)
        raise HTTPException(status_code=401, detail="Invalid SAHYOG webhook HMAC-SHA256 signature or expired timestamp.")

    data = await request.json()
    ticket_id = str(data.get("sahyog_ticket_id") or f"SHG-INC-{uuid.uuid4().hex[:6].upper()}")
    addr = str(data.get("wallet_address") or "").strip().strip('"').strip("'")
    network = str(data.get("network") or "").strip().lower()
    prefer_live = bool(data.get("prefer_live_blockchain", True))

    registry = get_adapter_registry()
    try:
        adapter = registry.get(network)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    vres = adapter.validate_address(addr)
    if not vres.valid:
        raise HTTPException(status_code=400, detail=f"Invalid wallet address: {vres.reason}")

    # Create or link investigation case owned by Senior Investigator
    system_owner = db.query(User).filter(User.role == UserRole.SENIOR_INVESTIGATOR.value).first() or db.query(User).first()
    case_ref = f"TRC-SHG-{ticket_id[-8:]}"
    case = db.query(InvestigationCase).filter(InvestigationCase.case_reference == case_ref).first()
    if not case:
        case = InvestigationCase(
            case_reference=case_ref,
            title=f"SAHYOG Ticket {ticket_id} — Automated VASP Attribution",
            description=f"Inbound wallet report via authenticated SAHYOG API webhook ({data.get('complaint_reference', 'N/A')}).",
            fraud_category=data.get("fraud_category", "Cyber Financial Fraud"),
            estimated_loss_display=data.get("reported_loss_inr"),
            status="UNDER_INVESTIGATION",
            priority="HIGH",
            data_provenance="LIVE_BLOCKCHAIN" if prefer_live else "DEMO_DATA",
            created_by=system_owner.id,
            assigned_to=system_owner.id,
        )
        db.add(case)
        db.flush()
        db.add(CaseAssignment(case_id=case.id, user_id=system_owner.id, assigned_by=system_owner.id))

    wallet = db.query(Wallet).filter(Wallet.network == network, Wallet.canonical_address == vres.canonical_address).first()
    if not wallet:
        wallet = Wallet(
            address=vres.address,
            canonical_address=vres.canonical_address,
            network=network,
            case_id=case.id,
            role_hint="suspect",
            data_provenance="LIVE_BLOCKCHAIN" if prefer_live else "DEMO_DATA",
        )
        db.add(wallet)
        db.flush()

    fetch_status = "SKIPPED"
    inserted_txs = 0
    provider_used = "local_db"
    crawl_summary = None
    if prefer_live:
        crawl_res = await run_recursive_live_crawl(
            db=db,
            start_address=vres.address,
            network=network,
            case_id=case.id,
            direction="outgoing",
            max_depth=2,
            max_wallets=5,
            tx_limit_per_wallet=15,
            prefer_live=True,
        )
        crawl_summary = crawl_res.get("crawl_summary")
        freeze_candidates = crawl_res.get("freeze_review_candidates", [])
        fetch_status = "LIVE_RECURSIVE_CRAWL_OK" if not crawl_summary.get("errors") else "PARTIAL_LIVE_CRAWL"
        inserted_txs = crawl_summary.get("total_new_live_txs", 0)
        provider_used = f"{network}_multi_hop_live_crawler"
    else:
        freeze_candidates = []
    recalculate_wallet_profile(db, wallet)

    attribution = attribute_wallet_to_vasps(db, wallet, case_id=case.id, max_hops=4, persist=True)
    ml_res = score_wallet_anomaly(db, wallet, case_id=case.id, persist=True)

    # Push automated attribution result back to SAHYOG Gateway over HMAC-signed HTTP!
    callback_payload = {
        "sahyog_ticket_id": ticket_id,
        "tracechain_case_ref": case.case_reference,
        "wallet_address": wallet.address,
        "network": network,
        "blockchain_fetch_status": fetch_status,
        "provider": provider_used,
        "transactions_ingested": inserted_txs,
        "multi_hop_crawl_summary": crawl_summary,
        "freeze_review_candidates": freeze_candidates,
        "nearest_vasp": attribution.get("nearest_vasp"),
        "attribution_status": attribution.get("overall_status"),
        "anomaly_score": ml_res.get("anomaly_score"),
        "risk_tier": ml_res.get("risk_tier"),
        "disclosure_draft_ready": True,
        "auto_submitted_legal_notice": False,
    }
    callback_res = await SahyogAPIClient().push_attribution_callback(ticket_id, callback_payload)

    rec = IntegrationRecord(
        integration_type="sahyog",
        case_id=case.id,
        external_reference=ticket_id,
        direction="inbound_webhook",
        status="CALLBACK_SENT" if callback_res["ok"] else "PROCESSED_LOCAL",
        mode="LIVE_HTTP_SANDBOX" if settings.SAHYOG_MODE != "live" else "LIVE_PRODUCTION",
        source="sahyog_hmac_webhook_v1",
        payload=data,
        response_metadata={**callback_payload, "callback_http_ok": callback_res["ok"], "callback_http_status": callback_res.get("http_status")},
        created_by=system_owner.id,
    )
    db.add(rec)
    append_audit_event(
        db, action="SAHYOG_WEBHOOK_AUTO_ATTRIBUTED", actor_email="sahyog-webhook",
        case_id=case.id, resource_type="wallet", resource_id=wallet.address,
        event_data={"ticket_id": ticket_id, "fetch_status": fetch_status, "vasp_status": attribution.get("overall_status"), "callback_ok": callback_res["ok"]},
        commit=True,
    )
    return {"case_reference": case.case_reference, "result": callback_payload, "callback": callback_res}


class TriggerSandboxWebhookRequest(BaseModel):
    wallet_address: str
    network: str = "ethereum"
    complaint_reference: Optional[str] = None
    prefer_live_blockchain: bool = True


@router.post("/integrations/sahyog/trigger-sandbox-inbound")
async def trigger_sandbox_inbound(body: TriggerSandboxWebhookRequest, user: User = Depends(get_current_user)):
    """Asks the standalone SAHYOG Sandbox Gateway (:8100) to dispatch a REAL HMAC-signed inbound webhook back into TRACECHAIN."""
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR])
    settings = get_settings()
    if settings.SAHYOG_MODE == "live":
        raise HTTPException(status_code=400, detail="Sandbox trigger is disabled in SAHYOG_MODE=live.")
    base = settings.SAHYOG_API_BASE.rstrip("/")
    try:
        async with httpx.AsyncClient(timeout=40.0) as client:
            resp = await client.post(
                f"{base}/api/v1/sandbox/dispatch-wallet-webhook",
                json=body.model_dump(),
            )
            if resp.status_code != 200:
                raise HTTPException(status_code=502, detail=f"SAHYOG Sandbox returned HTTP {resp.status_code}: {resp.text[:300]}")
            return resp.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"SAHYOG Sandbox Server ({base}) is not reachable: {exc}. Start it with backend/sahyog_sandbox_server.py (port 8100).",
        )
