from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.attribution.engine import attribute_wallet_to_vasps
from app.blockchain.base_adapter import FetchStatus
from app.blockchain.registry import (
    get_adapter_registry,
    persist_normalized_transactions,
    recalculate_wallet_profile,
)
from app.core.database import get_db
from app.core.permissions import UserRole, assert_case_access, require_roles
from app.evidence.audit import append_audit_event
from app.intelligence.correlation import discover_cross_complaint_links
from app.ml.anomaly import score_wallet_anomaly
from app.models.entities import CrossComplaintLink, InvestigationCase, Transaction, User, VASPAddressLabel, Wallet
from app.schemas import WalletAnalyzeRequest, WalletValidateRequest

router = APIRouter(tags=["Wallets & Transactions"])


@router.get("/wallets")
def list_wallets(
    network: str | None = Query(default=None),
    case_id: int | None = Query(default=None),
    search: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Wallet)
    if network:
        q = q.filter(Wallet.network == network.lower())
    if case_id is not None:
        assert_case_access(db, user, case_id, write=False)
        q = q.filter(Wallet.case_id == case_id)
    if search:
        q = q.filter(Wallet.address.ilike(f"%{search.strip()}%"))
    rows = q.order_by(Wallet.updated_at.desc() if hasattr(Wallet, "updated_at") else Wallet.id.desc()).limit(200).all()
    return {
        "wallets": [
            {
                "id": w.id,
                "address": w.address,
                "network": w.network,
                "case_id": w.case_id,
                "role_hint": w.role_hint,
                "total_incoming": w.total_incoming,
                "total_outgoing": w.total_outgoing,
                "incoming_tx_count": w.incoming_tx_count,
                "outgoing_tx_count": w.outgoing_tx_count,
                "unique_counterparties": w.unique_counterparties,
                "data_provenance": w.data_provenance,
                "provider": w.provider,
                "coverage_status": w.coverage_status,
                "first_observed_at": w.first_observed_at.isoformat() if w.first_observed_at else None,
                "last_observed_at": w.last_observed_at.isoformat() if w.last_observed_at else None,
                "last_analyzed_at": w.last_analyzed_at.isoformat() if w.last_analyzed_at else None,
            }
            for w in rows
        ]
    }


@router.post("/wallets/validate")
def validate_wallet(body: WalletValidateRequest, _user: User = Depends(get_current_user)):
    registry = get_adapter_registry()
    try:
        res = registry.detect_and_validate(body.address, body.network)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {
        "valid": res.valid,
        "network": res.network,
        "address": res.address,
        "canonical_address": res.canonical_address,
        "format_type": res.format_type,
        "checksum_valid": res.checksum_valid,
        "reason": res.reason,
    }


@router.post("/wallets/analyze")
async def analyze_wallet(body: WalletAnalyzeRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    if body.case_id is not None:
        assert_case_access(db, user, body.case_id, write=True)

    registry = get_adapter_registry()
    try:
        adapter = registry.get(body.network)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    vres = adapter.validate_address(body.address)
    if not vres.valid:
        raise HTTPException(status_code=400, detail=f"Invalid {body.network} address: {vres.reason}")

    wallet = db.query(Wallet).filter(
        Wallet.network == adapter.network,
        Wallet.canonical_address == vres.canonical_address,
    ).first()
    if not wallet:
        wallet = Wallet(
            address=vres.address,
            canonical_address=vres.canonical_address,
            network=adapter.network,
            case_id=body.case_id,
            role_hint=body.role_hint or "suspect",
            data_provenance="DEMO_DATA",
        )
        db.add(wallet)
        db.flush()
    elif body.case_id is not None and not wallet.case_id:
        wallet.case_id = body.case_id

    # Attempt live public blockchain API retrieval when requested
    fetch_status = "LOCAL_DATABASE"
    provider_used = wallet.provider or "local_db"
    error_message = ""
    limitations = []
    inserted_txs = 0
    is_partial = False
    live_meta = {}

    if body.prefer_live:
        resp = await adapter.fetch_address_activity(vres.address, limit=body.limit)
        fetch_status = resp.status.value
        provider_used = resp.provider
        error_message = resp.error_message
        limitations = resp.limitations
        is_partial = resp.is_partial
        live_meta = resp.metadata
        if resp.status == FetchStatus.OK and resp.transactions:
            inserted_txs = persist_normalized_transactions(db, resp.transactions, case_id=body.case_id or wallet.case_id)
            wallet.data_provenance = "LIVE_BLOCKCHAIN"
            wallet.provider = resp.provider
            wallet.coverage_status = "PARTIAL" if resp.is_partial else "OK"
        elif resp.status == FetchStatus.NO_TRANSACTIONS_FOUND:
            wallet.provider = resp.provider
            wallet.coverage_status = "NO_TRANSACTIONS_FOUND"
        else:
            # Never masquerade failed API call as empty history!
            wallet.coverage_status = resp.status.value

    wallet.last_analyzed_at = datetime.now(timezone.utc)
    recalculate_wallet_profile(db, wallet)

    # Run VASP attribution + ML anomaly assessment
    attribution = attribute_wallet_to_vasps(db, wallet, case_id=body.case_id or wallet.case_id, max_hops=4, persist=True)
    ml_result = score_wallet_anomaly(db, wallet, case_id=body.case_id or wallet.case_id, persist=True)
    if wallet.case_id:
        discover_cross_complaint_links(db, focus_case_id=wallet.case_id)

    append_audit_event(
        db, action="WALLET_ANALYZED", actor_id=user.id, actor_email=user.email,
        case_id=body.case_id or wallet.case_id, resource_type="wallet", resource_id=wallet.address,
        event_data={
            "network": wallet.network,
            "fetch_status": fetch_status,
            "provider": provider_used,
            "inserted_txs": inserted_txs,
            "vasp_status": attribution["overall_status"],
            "ml_score": ml_result["anomaly_score"],
        },
        commit=True,
    )

    txs = db.query(Transaction).filter(
        Transaction.network == wallet.network,
        (Transaction.from_address == wallet.canonical_address) | (Transaction.to_address == wallet.canonical_address),
    ).order_by(Transaction.timestamp.desc()).limit(50).all()

    return {
        "wallet": {
            "id": wallet.id,
            "address": wallet.address,
            "network": wallet.network,
            "case_id": wallet.case_id,
            "role_hint": wallet.role_hint,
            "total_incoming": wallet.total_incoming,
            "total_outgoing": wallet.total_outgoing,
            "incoming_tx_count": wallet.incoming_tx_count,
            "outgoing_tx_count": wallet.outgoing_tx_count,
            "unique_counterparties": wallet.unique_counterparties,
            "first_observed_at": wallet.first_observed_at.isoformat() if wallet.first_observed_at else None,
            "last_observed_at": wallet.last_observed_at.isoformat() if wallet.last_observed_at else None,
            "data_provenance": wallet.data_provenance,
            "coverage_status": wallet.coverage_status,
            "note": "Observed incoming/outgoing totals reflect indexed transfers only — NOT live wallet balance.",
        },
        "retrieval": {
            "status": fetch_status,
            "provider": provider_used,
            "inserted_new_transactions": inserted_txs,
            "is_partial": is_partial,
            "error_message": error_message,
            "limitations": limitations,
            "metadata": live_meta,
        },
        "transactions": [
            {
                "id": t.id,
                "transaction_hash": t.transaction_hash,
                "network": t.network,
                "block_number": t.block_number,
                "timestamp": t.timestamp.isoformat() if t.timestamp else None,
                "from_address": t.from_address,
                "to_address": t.to_address,
                "asset_symbol": t.asset_symbol,
                "amount": t.amount,
                "transaction_type": t.transaction_type,
                "provider": t.provider,
                "data_provenance": t.data_provenance,
            }
            for t in txs
        ],
        "attribution": attribution,
        "ml_assessment": ml_result,
    }


@router.get("/wallets/{wallet_id}")
def get_wallet(wallet_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    wallet = db.query(Wallet).filter(Wallet.id == wallet_id).first()
    if not wallet:
        raise HTTPException(status_code=404, detail="Wallet not found.")
    txs = db.query(Transaction).filter(
        Transaction.network == wallet.network,
        (Transaction.from_address == wallet.canonical_address) | (Transaction.to_address == wallet.canonical_address),
    ).order_by(Transaction.timestamp.desc()).limit(100).all()
    attr = attribute_wallet_to_vasps(db, wallet, persist=False)
    ml = score_wallet_anomaly(db, wallet, persist=False)
    return {
        "wallet": {
            "id": wallet.id, "address": wallet.address, "network": wallet.network,
            "case_id": wallet.case_id, "role_hint": wallet.role_hint,
            "total_incoming": wallet.total_incoming, "total_outgoing": wallet.total_outgoing,
            "incoming_tx_count": wallet.incoming_tx_count, "outgoing_tx_count": wallet.outgoing_tx_count,
            "unique_counterparties": wallet.unique_counterparties,
            "first_observed_at": wallet.first_observed_at.isoformat() if wallet.first_observed_at else None,
            "last_observed_at": wallet.last_observed_at.isoformat() if wallet.last_observed_at else None,
            "data_provenance": wallet.data_provenance, "provider": wallet.provider,
            "coverage_status": wallet.coverage_status,
        },
        "transactions": [
            {
                "id": t.id, "transaction_hash": t.transaction_hash, "network": t.network,
                "block_number": t.block_number, "timestamp": t.timestamp.isoformat() if t.timestamp else None,
                "from_address": t.from_address, "to_address": t.to_address,
                "asset_symbol": t.asset_symbol, "amount": t.amount, "fee": t.fee,
                "transaction_type": t.transaction_type, "provider": t.provider,
                "data_provenance": t.data_provenance,
            }
            for t in txs
        ],
        "attribution": attr,
        "ml_assessment": ml,
    }


@router.get("/transactions")
def list_transactions(
    network: str | None = Query(default=None),
    asset: str | None = Query(default=None),
    provenance: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    q = db.query(Transaction)
    if network:
        q = q.filter(Transaction.network == network.lower())
    if asset:
        q = q.filter(Transaction.asset_symbol == asset.upper())
    if provenance:
        q = q.filter(Transaction.data_provenance == provenance.upper())
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(
            (Transaction.transaction_hash.ilike(s))
            | (Transaction.from_address.ilike(s))
            | (Transaction.to_address.ilike(s))
        )
    rows = q.order_by(Transaction.timestamp.desc()).limit(limit).all()
    return {
        "total": len(rows),
        "transactions": [
            {
                "id": t.id,
                "transaction_hash": t.transaction_hash,
                "log_index": t.log_index,
                "network": t.network,
                "block_number": t.block_number,
                "timestamp": t.timestamp.isoformat() if t.timestamp else None,
                "from_address": t.from_address,
                "to_address": t.to_address,
                "asset_symbol": t.asset_symbol,
                "asset_contract": t.asset_contract,
                "amount": t.amount,
                "fee": t.fee,
                "transaction_type": t.transaction_type,
                "transaction_status": t.transaction_status,
                "provider": t.provider,
                "adapter_version": t.adapter_version,
                "data_provenance": t.data_provenance,
                "case_id": t.case_id,
                "raw_data": t.raw_data,
                "retrieved_at": t.retrieved_at.isoformat() if t.retrieved_at else None,
            }
            for t in rows
        ],
    }


@router.get("/wallets/{wallet_id}/counterparties")
def get_wallet_counterparties(
    wallet_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns ranked counterparties interacting with the wallet plus any known VASP labels."""
    wallet = db.query(Wallet).filter(Wallet.id == wallet_id).first()
    if not wallet:
        raise HTTPException(status_code=404, detail="Wallet not found.")
    addr = wallet.canonical_address
    txs = db.query(Transaction).filter(
        Transaction.network == wallet.network,
        (Transaction.from_address == addr) | (Transaction.to_address == addr),
    ).all()

    labels = {
        lbl.canonical_address: lbl
        for lbl in db.query(VASPAddressLabel).filter(VASPAddressLabel.network == wallet.network).all()
    }

    stats: dict[str, dict] = {}
    for t in txs:
        if t.from_address == addr and t.to_address != addr:
            cp = t.to_address
            direction = "outgoing"
        elif t.to_address == addr and t.from_address != addr:
            cp = t.from_address
            direction = "incoming"
        else:
            continue
        entry = stats.setdefault(cp, {
            "address": cp,
            "network": wallet.network,
            "incoming_count": 0,
            "outgoing_count": 0,
            "incoming_volume": 0.0,
            "outgoing_volume": 0.0,
            "total_txs": 0,
            "assets": set(),
            "last_seen": None,
            "vasp_label": None,
        })
        entry["total_txs"] += 1
        entry["assets"].add(t.asset_symbol)
        if direction == "incoming":
            entry["incoming_count"] += 1
            entry["incoming_volume"] += float(t.amount or 0.0)
        else:
            entry["outgoing_count"] += 1
            entry["outgoing_volume"] += float(t.amount or 0.0)
        if t.timestamp and (entry["last_seen"] is None or t.timestamp > entry["last_seen"]):
            entry["last_seen"] = t.timestamp

    rows = []
    for cp, e in sorted(stats.items(), key=lambda kv: kv[1]["total_txs"], reverse=True)[:limit]:
        lbl = labels.get(cp)
        rows.append({
            "address": e["address"],
            "network": e["network"],
            "incoming_count": e["incoming_count"],
            "outgoing_count": e["outgoing_count"],
            "incoming_volume": round(e["incoming_volume"], 6),
            "outgoing_volume": round(e["outgoing_volume"], 6),
            "total_txs": e["total_txs"],
            "assets": sorted(e["assets"]),
            "last_seen": e["last_seen"].isoformat() if e["last_seen"] else None,
            "vasp_name": lbl.vasp.name if lbl and lbl.vasp else None,
            "address_type": lbl.address_type if lbl else None,
            "verification_status": lbl.verification_status if lbl else "UNKNOWN",
        })

    return {
        "wallet_id": wallet.id,
        "wallet_address": wallet.address,
        "network": wallet.network,
        "total_counterparties": len(stats),
        "counterparties": rows,
        "note": "Counterparty interaction does not establish shared ownership.",
    }


@router.get("/transactions/{transaction_id}")
def get_transaction_detail(
    transaction_id: int,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns full forensic detail and provenance for a single indexed transaction."""
    t = db.query(Transaction).filter(Transaction.id == transaction_id).first()
    if not t:
        raise HTTPException(status_code=404, detail="Transaction not found.")
    return {
        "id": t.id,
        "transaction_hash": t.transaction_hash,
        "log_index": t.log_index,
        "network": t.network,
        "chain_id": t.chain_id,
        "block_number": t.block_number,
        "timestamp": t.timestamp.isoformat() if t.timestamp else None,
        "from_address": t.from_address,
        "to_address": t.to_address,
        "asset_symbol": t.asset_symbol,
        "asset_contract": t.asset_contract,
        "amount": t.amount,
        "amount_raw": t.amount_raw,
        "fee": t.fee,
        "transaction_type": t.transaction_type,
        "transaction_status": t.transaction_status,
        "provider": t.provider,
        "adapter_version": t.adapter_version,
        "data_provenance": t.data_provenance,
        "case_id": t.case_id,
        "raw_data": t.raw_data,
        "retrieved_at": t.retrieved_at.isoformat() if t.retrieved_at else None,
    }


@router.get("/adapters/status")
def adapters_status(_user: User = Depends(get_current_user)):
    return {"adapters": get_adapter_registry().list_statuses()}
