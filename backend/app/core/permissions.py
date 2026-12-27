from enum import Enum
from typing import Iterable, Set
from fastapi import HTTPException, status
from sqlalchemy.orm import Session


class UserRole(str, Enum):
    SYSTEM_ADMIN = "system_admin"
    SENIOR_INVESTIGATOR = "senior_investigator"
    INVESTIGATOR = "investigator"
    FORENSIC_ANALYST = "forensic_analyst"
    AUDITOR = "auditor"


ROLE_LABELS = {
    UserRole.SYSTEM_ADMIN: "System Administrator",
    UserRole.SENIOR_INVESTIGATOR: "Senior Investigator",
    UserRole.INVESTIGATOR: "Investigator",
    UserRole.FORENSIC_ANALYST: "Forensic Analyst",
    UserRole.AUDITOR: "Read-Only Auditor",
}

ROLE_PERMISSIONS = {
    UserRole.SYSTEM_ADMIN: {
        "admin:all", "users:manage", "integrations:manage", "audit:read",
        "cases:read_all", "cases:write", "cases:assign", "evidence:verify",
        "vasp:write", "reports:approve",
    },
    UserRole.SENIOR_INVESTIGATOR: {
        "cases:read_all", "cases:write", "cases:assign", "complaints:write",
        "wallets:analyze", "tracing:run", "vasp:read", "vasp:write",
        "correlations:review", "evidence:write", "evidence:verify",
        "reports:generate", "reports:approve", "audit:read", "integrations:draft",
        "integrations:approve",
    },
    UserRole.INVESTIGATOR: {
        "cases:read_assigned", "cases:write_assigned", "complaints:write",
        "wallets:analyze", "tracing:run", "vasp:read", "correlations:read",
        "evidence:write", "evidence:verify", "reports:generate", "integrations:draft",
    },
    UserRole.FORENSIC_ANALYST: {
        "cases:read_assigned", "wallets:analyze", "tracing:run", "vasp:read",
        "vasp:write", "correlations:read", "evidence:write", "evidence:verify",
        "reports:generate",
    },
    UserRole.AUDITOR: {
        "cases:read_all", "vasp:read", "evidence:verify", "audit:read",
    },
}


def has_permission(role: str, permission: str) -> bool:
    try:
        r = UserRole(role)
    except ValueError:
        return False
    perms = ROLE_PERMISSIONS.get(r, set())
    return "admin:all" in perms or permission in perms


def require_roles(user_role: str, allowed_roles: Iterable[UserRole]) -> None:
    allowed_values = {r.value if isinstance(r, UserRole) else r for r in allowed_roles}
    if user_role not in allowed_values:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Role '{user_role}' is not authorized for this operation.",
        )


def can_access_all_cases(role: str) -> bool:
    return role in {
        UserRole.SYSTEM_ADMIN.value,
        UserRole.SENIOR_INVESTIGATOR.value,
        UserRole.AUDITOR.value,
    }


def get_accessible_case_ids(db: Session, user) -> Set[int] | None:
    """Returns None if user can access all cases, or explicit set of assigned/created case IDs."""
    from app.models.entities import InvestigationCase, CaseAssignment

    if can_access_all_cases(user.role):
        return None
    assigned = db.query(CaseAssignment.case_id).filter(CaseAssignment.user_id == user.id).all()
    owned = db.query(InvestigationCase.id).filter(
        (InvestigationCase.created_by == user.id) | (InvestigationCase.assigned_to == user.id)
    ).all()
    return {row[0] for row in assigned} | {row[0] for row in owned}


def assert_case_access(db: Session, user, case_id: int, write: bool = False):
    """ABAC check enforcing both role permissions and case-level assignment."""
    from app.models.entities import InvestigationCase

    case = db.query(InvestigationCase).filter(InvestigationCase.id == case_id).first()
    if not case:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Investigation case not found")

    if write and user.role == UserRole.AUDITOR.value:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Read-only auditors cannot modify investigation records.",
        )

    accessible = get_accessible_case_ids(db, user)
    if accessible is not None and case_id not in accessible:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: you are not assigned to this investigation case.",
        )
    return case
