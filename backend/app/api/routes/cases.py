import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.permissions import (
    UserRole,
    assert_case_access,
    get_accessible_case_ids,
    require_roles,
)
from app.evidence.audit import append_audit_event
from app.models.entities import (
    AttributionFinding,
    CaseAssignment,
    CaseNote,
    Complaint,
    CrossComplaintLink,
    EvidenceItem,
    InvestigationCase,
    MLAssessment,
    Transaction,
    User,
    Wallet,
)
from app.schemas import CaseAssignRequest, CaseCreateRequest, CaseNoteRequest, CaseUpdateRequest

router = APIRouter(tags=["Investigation Cases"])

VALID_STATUSES = {"NEW", "UNDER_INVESTIGATION", "PENDING_REVIEW", "COMPLETED", "ARCHIVED"}


def _serialize_case(db: Session, c: InvestigationCase, user_map: dict | None = None) -> dict:
    if user_map is None:
        user_map = {u.id: u.display_name for u in db.query(User.id, User.display_name).all()}
    return {
        "id": c.id,
        "case_reference": c.case_reference,
        "title": c.title,
        "description": c.description,
        "fraud_category": c.fraud_category,
        "estimated_loss_display": c.estimated_loss_display,
        "status": c.status,
        "priority": c.priority,
        "data_provenance": c.data_provenance,
        "created_by": c.created_by,
        "created_by_name": user_map.get(c.created_by, "Unknown"),
        "assigned_to": c.assigned_to,
        "assigned_to_name": user_map.get(c.assigned_to, "Unassigned") if c.assigned_to else "Unassigned",
        "wallet_count": db.query(Wallet).filter(Wallet.case_id == c.id).count(),
        "tx_count": db.query(Transaction).filter(Transaction.case_id == c.id).count(),
        "evidence_count": db.query(EvidenceItem).filter(EvidenceItem.case_id == c.id).count(),
        "attribution_count": db.query(AttributionFinding).filter(AttributionFinding.case_id == c.id).count(),
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
    }


@router.get("/cases")
def list_cases(
    status: str | None = Query(default=None),
    search: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    accessible = get_accessible_case_ids(db, user)
    q = db.query(InvestigationCase)
    if accessible is not None:
        if not accessible:
            return {"cases": [], "total": 0}
        q = q.filter(InvestigationCase.id.in_(list(accessible)))
    if status:
        q = q.filter(InvestigationCase.status == status.upper())
    if search:
        s = f"%{search.strip()}%"
        q = q.filter(
            (InvestigationCase.title.ilike(s))
            | (InvestigationCase.case_reference.ilike(s))
            | (InvestigationCase.fraud_category.ilike(s))
        )
    rows = q.order_by(InvestigationCase.updated_at.desc()).all()
    user_map = {u.id: u.display_name for u in db.query(User.id, User.display_name).all()}
    return {"cases": [_serialize_case(db, c, user_map) for c in rows], "total": len(rows)}


@router.post("/cases")
def create_case(body: CaseCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR])
    ref = f"TRC-2026-{uuid.uuid4().hex[:6].upper()}"
    c = InvestigationCase(
        case_reference=ref,
        title=body.title.strip(),
        description=body.description.strip(),
        fraud_category=body.fraud_category,
        estimated_loss_display=body.estimated_loss_display,
        priority=body.priority.upper(),
        status="NEW",
        data_provenance="INVESTIGATOR_VERIFIED",
        created_by=user.id,
        assigned_to=body.assigned_to or user.id,
    )
    db.add(c)
    db.flush()
    db.add(CaseAssignment(case_id=c.id, user_id=c.assigned_to, assigned_by=user.id))
    append_audit_event(
        db, action="CASE_CREATED", actor_id=user.id, actor_email=user.email,
        case_id=c.id, resource_type="case", resource_id=c.case_reference,
        event_data={"title": c.title, "priority": c.priority}, commit=True,
    )
    return _serialize_case(db, c)


@router.get("/cases/{case_id}")
def get_case_detail(case_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = assert_case_access(db, user, case_id, write=False)
    append_audit_event(
        db, action="CASE_ACCESSED", actor_id=user.id, actor_email=user.email,
        case_id=case.id, resource_type="case", resource_id=case.case_reference, commit=True,
    )
    user_map = {u.id: u.display_name for u in db.query(User.id, User.display_name).all()}
    notes = db.query(CaseNote).filter(CaseNote.case_id == case.id).order_by(CaseNote.created_at.desc()).all()
    wallets = db.query(Wallet).filter(Wallet.case_id == case.id).all()
    txs = db.query(Transaction).filter(Transaction.case_id == case.id).order_by(Transaction.timestamp.desc()).limit(50).all()
    complaints = db.query(Complaint).filter(Complaint.case_id == case.id).all()
    attributions = db.query(AttributionFinding).filter(AttributionFinding.case_id == case.id).all()
    ml_runs = db.query(MLAssessment).filter(MLAssessment.case_id == case.id).order_by(MLAssessment.created_at.desc()).limit(10).all()
    evidence = db.query(EvidenceItem).filter(EvidenceItem.case_id == case.id).all()
    links = db.query(CrossComplaintLink).filter(
        (CrossComplaintLink.source_case_id == case.id) | (CrossComplaintLink.target_case_id == case.id)
    ).all()

    return {
        "case": _serialize_case(db, case, user_map),
        "notes": [
            {
                "id": n.id, "content": n.content, "note_type": n.note_type,
                "author_name": user_map.get(n.author_id, "Unknown"),
                "created_at": n.created_at.isoformat(),
            }
            for n in notes
        ],
        "wallets": [
            {
                "id": w.id, "address": w.address, "network": w.network, "role_hint": w.role_hint,
                "total_incoming": w.total_incoming, "total_outgoing": w.total_outgoing,
                "incoming_tx_count": w.incoming_tx_count, "outgoing_tx_count": w.outgoing_tx_count,
                "unique_counterparties": w.unique_counterparties, "data_provenance": w.data_provenance,
                "coverage_status": w.coverage_status, "provider": w.provider,
            }
            for w in wallets
        ],
        "transactions": [
            {
                "id": t.id, "transaction_hash": t.transaction_hash, "network": t.network,
                "from_address": t.from_address, "to_address": t.to_address,
                "asset_symbol": t.asset_symbol, "amount": t.amount, "transaction_type": t.transaction_type,
                "timestamp": t.timestamp.isoformat() if t.timestamp else None,
                "provider": t.provider, "data_provenance": t.data_provenance,
            }
            for t in txs
        ],
        "complaints": [
            {
                "id": cp.id, "external_reference": cp.external_reference, "source": cp.source,
                "original_filename": cp.original_filename, "sha256_hash": cp.sha256_hash,
                "processing_status": cp.processing_status, "extracted_data": cp.extracted_data,
                "confirmed_data": cp.confirmed_data, "created_at": cp.created_at.isoformat(),
            }
            for cp in complaints
        ],
        "attributions": [
            {
                "id": a.id, "wallet_id": a.wallet_id, "vasp_id": a.vasp_id,
                "hop_distance": a.hop_distance, "transaction_hash": a.transaction_hash,
                "attribution_status": a.attribution_status, "explanation": a.explanation,
                "supporting_evidence": a.supporting_evidence, "limitations": a.limitations,
                "data_provenance": a.data_provenance,
            }
            for a in attributions
        ],
        "ml_assessments": [
            {
                "id": m.id, "wallet_id": m.wallet_id, "model_name": m.model_name,
                "model_version": m.model_version, "is_experimental": m.is_experimental,
                "anomaly_score": m.anomaly_score, "risk_tier": m.risk_tier,
                "decision_label": m.decision_label, "typologies_detected": m.typologies_detected,
                "feature_contributions": m.feature_contributions, "limitations": m.limitations,
            }
            for m in ml_runs
        ],
        "evidence": [
            {
                "id": e.id, "evidence_ref": e.evidence_ref, "title": e.title,
                "evidence_type": e.evidence_type, "sha256_hash": e.sha256_hash,
                "verification_status": e.verification_status, "data_provenance": e.data_provenance,
                "collected_at": e.collected_at.isoformat(),
            }
            for e in evidence
        ],
        "cross_complaint_count": len(links),
    }


@router.patch("/cases/{case_id}")
def update_case(case_id: int, body: CaseUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = assert_case_access(db, user, case_id, write=True)
    if body.title is not None:
        case.title = body.title.strip()
    if body.description is not None:
        case.description = body.description.strip()
    if body.fraud_category is not None:
        case.fraud_category = body.fraud_category
    if body.status is not None:
        if body.status.upper() not in VALID_STATUSES:
            raise HTTPException(status_code=400, detail="Invalid case status.")
        case.status = body.status.upper()
    if body.priority is not None:
        case.priority = body.priority.upper()
    append_audit_event(
        db, action="CASE_UPDATED", actor_id=user.id, actor_email=user.email,
        case_id=case.id, resource_type="case", resource_id=case.case_reference,
        event_data={"status": case.status, "priority": case.priority}, commit=True,
    )
    return _serialize_case(db, case)


@router.post("/cases/{case_id}/assign")
def assign_case(case_id: int, body: CaseAssignRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR])
    case = assert_case_access(db, user, case_id, write=True)
    target = db.query(User).filter(User.id == body.user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="Target user not found.")
    case.assigned_to = target.id
    exists = db.query(CaseAssignment).filter(CaseAssignment.case_id == case.id, CaseAssignment.user_id == target.id).first()
    if not exists:
        db.add(CaseAssignment(case_id=case.id, user_id=target.id, assigned_by=user.id))
    append_audit_event(
        db, action="CASE_ASSIGNED", actor_id=user.id, actor_email=user.email,
        case_id=case.id, resource_type="case", resource_id=case.case_reference,
        event_data={"assigned_to": target.email}, commit=True,
    )
    return {"message": f"Case {case.case_reference} assigned to {target.display_name}."}


@router.post("/cases/{case_id}/notes")
def add_note(case_id: int, body: CaseNoteRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    case = assert_case_access(db, user, case_id, write=True)
    n = CaseNote(case_id=case.id, author_id=user.id, content=body.content.strip(), note_type=body.note_type)
    db.add(n)
    db.flush()
    append_audit_event(
        db, action="CASE_NOTE_ADDED", actor_id=user.id, actor_email=user.email,
        case_id=case.id, resource_type="note", resource_id=str(n.id), commit=True,
    )
    return {"id": n.id, "content": n.content, "note_type": n.note_type, "created_at": n.created_at.isoformat()}
