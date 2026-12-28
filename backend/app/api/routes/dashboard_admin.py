from collections import Counter
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.blockchain.registry import get_adapter_registry
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import ROLE_LABELS, UserRole, get_accessible_case_ids, require_roles


def _role_label(role: str) -> str:
    try:
        return ROLE_LABELS.get(UserRole(role), role.replace("_", " ").title())
    except ValueError:
        return role.replace("_", " ").title()
from app.core.security import hash_password
from app.evidence.audit import append_audit_event, verify_audit_chain
from app.graph_engine.engine import neo4j_status
from app.models.entities import (
    AttributionFinding,
    AuditEvent,
    BackgroundJob,
    CrossChainCorrelation,
    CrossComplaintLink,
    EvidenceItem,
    InvestigationCase,
    MLAssessment,
    Report,
    Transaction,
    User,
    VASP,
    Wallet,
)

router = APIRouter(tags=["Dashboard, Health & Admin"])
settings = get_settings()


@router.get("/health")
def health():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "demo_mode": settings.DEMO_MODE,
        "auth_mode": settings.AUTH_MODE,
        "live_blockchain_apis": settings.ENABLE_LIVE_BLOCKCHAIN_APIS,
    }


@router.get("/health/ready")
def health_ready(db: Session = Depends(get_db)):
    try:
        db.query(User.id).first()
        db_ok = True
    except Exception:
        db_ok = False
    return {"ready": db_ok, "database": "ok" if db_ok else "error", "graph": neo4j_status()}


@router.get("/dashboard/overview")
def dashboard_overview(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    accessible = get_accessible_case_ids(db, user)
    cq = db.query(InvestigationCase)
    if accessible is not None:
        cq = cq.filter(InvestigationCase.id.in_(list(accessible))) if accessible else cq.filter(InvestigationCase.id == -1)
    cases = cq.all()

    wallets = db.query(Wallet).all()
    txs = db.query(Transaction).all()
    findings = db.query(AttributionFinding).all()
    links = db.query(CrossComplaintLink).all()
    evs = db.query(EvidenceItem).all()
    mls = db.query(MLAssessment).all()
    xc = db.query(CrossChainCorrelation).all()
    reports = db.query(Report).all()
    vasp_map = {v.id: v.name for v in db.query(VASP).all()}

    net_counts = Counter(t.network.upper() for t in txs)
    asset_vol = Counter()
    for t in txs:
        asset_vol[t.asset_symbol] += float(t.amount or 0)
    status_counts = Counter(c.status for c in cases)
    vasp_attr_counts = Counter(f.attribution_status for f in findings)
    risk_counts = Counter(m.risk_tier for m in mls)

    # Monthly/day timeline from tx timestamps
    timeline_counter = Counter()
    for t in txs:
        if t.timestamp:
            timeline_counter[t.timestamp.strftime("%Y-%m-%d")] += 1
    tx_timeline = [{"date": k, "transactions": v} for k, v in sorted(timeline_counter.items())[-14:]]

    recent_audit = db.query(AuditEvent).order_by(AuditEvent.sequence.desc()).limit(8).all()
    audit_chain = verify_audit_chain(db)

    return {
        "demo_mode": settings.DEMO_MODE,
        "provenance_banner": (
            "Mixed / DEMO MODE active — demonstration records are explicitly tagged DEMO_DATA and never mixed silently with LIVE_BLOCKCHAIN records."
            if settings.DEMO_MODE
            else "Live environment active."
        ),
        "kpis": {
            "total_cases": len(cases),
            "active_cases": sum(1 for c in cases if c.status in ("NEW", "UNDER_INVESTIGATION", "PENDING_REVIEW")),
            "wallets_analyzed": len(wallets),
            "transactions_analyzed": len(txs),
            "vasp_attributions": len(findings),
            "cross_complaint_links": len(links),
            "cross_chain_correlations": len(xc),
            "evidence_items": len(evs),
            "reports_generated": len(reports),
            "high_priority_wallets": sum(1 for m in mls if m.risk_tier == "HIGH_REVIEW_PRIORITY"),
            "audit_chain_status": audit_chain["status"],
        },
        "charts": {
            "network_distribution": [{"name": k, "count": v} for k, v in net_counts.items()],
            "case_status_distribution": [{"name": k.replace("_", " "), "count": v} for k, v in status_counts.items()],
            "vasp_attribution_tiers": [{"name": k.replace("_", " "), "count": v} for k, v in vasp_attr_counts.items()],
            "risk_distribution": [{"name": k.replace("_", " "), "count": v} for k, v in risk_counts.items()],
            "transaction_timeline": tx_timeline,
        },
        "recent_cases": [
            {
                "id": c.id,
                "case_reference": c.case_reference,
                "title": c.title,
                "fraud_category": c.fraud_category,
                "status": c.status,
                "priority": c.priority,
                "data_provenance": c.data_provenance,
                "updated_at": c.updated_at.isoformat(),
            }
            for c in sorted(cases, key=lambda x: x.updated_at, reverse=True)[:6]
        ],
        "recent_vasp_findings": [
            {
                "id": f.id,
                "vasp_name": vasp_map.get(f.vasp_id, "Unknown"),
                "status": f.attribution_status,
                "hop_distance": f.hop_distance,
                "data_provenance": f.data_provenance,
            }
            for f in findings[:6]
        ],
        "recent_activity": [
            {
                "sequence": a.sequence,
                "action": a.action,
                "actor_email": a.actor_email,
                "resource_id": a.resource_id,
                "created_at": a.created_at.isoformat(),
            }
            for a in recent_audit
        ],
    }


@router.get("/admin/system-status")
def admin_system_status(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.AUDITOR, UserRole.SENIOR_INVESTIGATOR])
    jobs = db.query(BackgroundJob).order_by(BackgroundJob.created_at.desc()).limit(20).all()
    return {
        "database_url_scheme": settings.DATABASE_URL.split("://")[0],
        "auth_mode": settings.AUTH_MODE,
        "storage_backend": settings.STORAGE_BACKEND,
        "redis_enabled": settings.REDIS_ENABLED,
        "vault_enabled": settings.VAULT_ENABLED,
        "llm_provider": settings.LLM_PROVIDER,
        "demo_mode": settings.DEMO_MODE,
        "graph_engine": neo4j_status(),
        "adapters": get_adapter_registry().list_statuses(),
        "audit_chain": verify_audit_chain(db),
        "background_jobs": [
            {
                "job_id": j.job_id,
                "job_type": j.job_type,
                "status": j.status,
                "progress": j.progress,
                "message": j.message,
                "created_at": j.created_at.isoformat(),
            }
            for j in jobs
        ],
    }


class UserCreateRequest(BaseModel):
    email: str = Field(..., min_length=5, max_length=255)
    display_name: str = Field(..., min_length=2, max_length=150)
    role: str = Field(default="investigator")
    password: str = Field(..., min_length=10, max_length=128)
    department: str | None = Field(default=None, max_length=150)
    badge_id: str | None = Field(default=None, max_length=64)


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, max_length=150)
    role: str | None = None
    status: str | None = None
    department: str | None = Field(default=None, max_length=150)


@router.get("/users")
def list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR])
    rows = db.query(User).order_by(User.created_at.asc()).all()
    return {
        "users": [
            {
                "id": u.id,
                "email": u.email,
                "display_name": u.display_name,
                "role": u.role,
                "role_label": _role_label(u.role),
                "department": u.department,
                "badge_id": u.badge_id,
                "status": u.status,
                "mfa_enabled": u.mfa_enabled,
                "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
                "created_at": u.created_at.isoformat(),
            }
            for u in rows
        ]
    }


@router.post("/users")
def create_user(body: UserCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN])
    valid_roles = {r.value for r in UserRole}
    if body.role not in valid_roles:
        raise HTTPException(status_code=400, detail=f"Invalid role. Allowed: {sorted(valid_roles)}")
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="User with this email already exists.")

    new_user = User(
        email=email,
        display_name=body.display_name.strip(),
        role=body.role,
        password_hash=hash_password(body.password),
        department=body.department,
        badge_id=body.badge_id,
        status="active",
    )
    db.add(new_user)
    db.flush()
    append_audit_event(
        db, action="USER_CREATED", actor_id=user.id, actor_email=user.email,
        resource_type="user", resource_id=str(new_user.id),
        event_data={"email": new_user.email, "role": new_user.role},
        commit=True,
    )
    return {
        "id": new_user.id,
        "email": new_user.email,
        "display_name": new_user.display_name,
        "role": new_user.role,
        "role_label": _role_label(new_user.role),
        "status": new_user.status,
    }


@router.patch("/users/{user_id}")
def update_user(
    user_id: int,
    body: UserUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN])
    target = db.query(User).filter(User.id == user_id).first()
    if not target:
        raise HTTPException(status_code=404, detail="User not found.")
    changes = {}
    if body.display_name is not None:
        target.display_name = body.display_name.strip()
        changes["display_name"] = target.display_name
    if body.department is not None:
        target.department = body.department
        changes["department"] = body.department
    if body.role is not None:
        valid_roles = {r.value for r in UserRole}
        if body.role not in valid_roles:
            raise HTTPException(status_code=400, detail=f"Invalid role. Allowed: {sorted(valid_roles)}")
        target.role = body.role
        changes["role"] = body.role
    if body.status is not None:
        if body.status not in ("active", "disabled"):
            raise HTTPException(status_code=400, detail="Status must be 'active' or 'disabled'.")
        target.status = body.status
        changes["status"] = body.status
    db.flush()
    append_audit_event(
        db, action="USER_UPDATED", actor_id=user.id, actor_email=user.email,
        resource_type="user", resource_id=str(target.id),
        event_data=changes,
        commit=True,
    )
    return {
        "id": target.id,
        "email": target.email,
        "display_name": target.display_name,
        "role": target.role,
        "role_label": _role_label(target.role),
        "status": target.status,
    }
