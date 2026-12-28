from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.core.permissions import ROLE_LABELS, ROLE_PERMISSIONS, UserRole, require_roles
from app.core.security import (
    create_access_token,
    create_refresh_token_raw,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    hash_token,
    verify_password,
    verify_totp_code,
)
from app.cryptography.vault import get_crypto_manager
from app.evidence.audit import append_audit_event
from app.models.entities import RefreshToken, User
from app.schemas import LoginRequest, MFAVerifyRequest, RefreshRequest, UserCreateRequest, UserUpdateRequest

router = APIRouter(tags=["Authentication & Users"])
settings = get_settings()


def _serialize_user(u: User) -> dict:
    perms = []
    try:
        perms = sorted(ROLE_PERMISSIONS.get(UserRole(u.role), set()))
    except ValueError:
        pass
    return {
        "id": u.id,
        "email": u.email,
        "display_name": u.display_name,
        "badge_id": u.badge_id,
        "department": u.department,
        "role": u.role,
        "role_label": ROLE_LABELS.get(UserRole(u.role), u.role) if u.role in [r.value for r in UserRole] else u.role,
        "mfa_enabled": u.mfa_enabled,
        "status": u.status,
        "permissions": perms,
        "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
        "created_at": u.created_at.isoformat() if u.created_at else None,
    }


@router.post("/auth/login")
def login(body: LoginRequest, db: Session = Depends(get_db)):
    if settings.AUTH_MODE == "keycloak":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="AUTH_MODE=keycloak is active. Authenticate via Keycloak OIDC endpoint.",
        )

    user = db.query(User).filter(User.email == body.email.strip().lower()).first()
    if not user or not user.password_hash or not verify_password(body.password, user.password_hash):
        append_audit_event(
            db,
            action="AUTH_LOGIN_FAILED",
            actor_email=body.email.strip().lower(),
            resource_type="auth",
            event_data={"reason": "invalid_credentials"},
            commit=True,
        )
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    if user.status != "active":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="User account is disabled.")

    if user.mfa_enabled:
        if not body.totp_code:
            return {"mfa_required": True, "message": "Enter the 6-digit TOTP code from your authenticator app."}
        if not verify_totp_code(get_crypto_manager().decrypt_field(user.mfa_secret or ""), body.totp_code):
            append_audit_event(
                db, action="AUTH_MFA_FAILED", actor_id=user.id, actor_email=user.email, commit=True
            )
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid MFA code.")

    user.last_login_at = datetime.now(timezone.utc)
    access_token = create_access_token(str(user.id), user.role, user.email)
    raw_refresh = create_refresh_token_raw()
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(raw_refresh),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS),
    ))
    append_audit_event(
        db,
        action="AUTH_LOGIN_SUCCESS",
        actor_id=user.id,
        actor_email=user.email,
        resource_type="auth",
        event_data={"role": user.role, "mfa_used": user.mfa_enabled},
        commit=True,
    )
    return {
        "mfa_required": False,
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.JWT_ACCESS_EXPIRE_MINUTES * 60,
        "user": _serialize_user(user),
    }


@router.post("/auth/refresh")
def refresh_token(body: RefreshRequest, db: Session = Depends(get_db)):
    th = hash_token(body.refresh_token)
    rec = db.query(RefreshToken).filter(RefreshToken.token_hash == th, RefreshToken.revoked == False).first()
    if not rec:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or revoked refresh token.")
    exp = rec.expires_at if rec.expires_at.tzinfo else rec.expires_at.replace(tzinfo=timezone.utc)
    if exp < datetime.now(timezone.utc):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token expired.")

    user = db.query(User).filter(User.id == rec.user_id, User.status == "active").first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive.")

    # Rotate refresh token
    rec.revoked = True
    new_raw = create_refresh_token_raw()
    db.add(RefreshToken(
        user_id=user.id,
        token_hash=hash_token(new_raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=settings.JWT_REFRESH_EXPIRE_DAYS),
    ))
    db.commit()
    return {
        "access_token": create_access_token(str(user.id), user.role, user.email),
        "refresh_token": new_raw,
        "token_type": "bearer",
    }


@router.post("/auth/logout")
def logout(body: RefreshRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    th = hash_token(body.refresh_token)
    rec = db.query(RefreshToken).filter(RefreshToken.token_hash == th, RefreshToken.user_id == user.id).first()
    if rec:
        rec.revoked = True
    append_audit_event(db, action="AUTH_LOGOUT", actor_id=user.id, actor_email=user.email, commit=True)
    return {"message": "Signed out and refresh token revoked."}


@router.get("/auth/me")
def me(user: User = Depends(get_current_user)):
    return {
        "user": _serialize_user(user),
        "auth_mode": settings.AUTH_MODE,
        "demo_mode": settings.DEMO_MODE,
    }


@router.post("/auth/mfa/setup")
def setup_mfa(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    secret = generate_totp_secret()
    user.mfa_secret = get_crypto_manager().encrypt_field(secret)
    db.commit()
    return {
        "secret": secret,
        "provisioning_uri": get_totp_uri(secret, user.email),
        "storage_encryption": "AES-256-GCM",
        "message": "Scan this URI in an authenticator app, then verify with POST /auth/mfa/enable.",
    }


@router.post("/auth/mfa/enable")
def enable_mfa(body: MFAVerifyRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    plain_secret = get_crypto_manager().decrypt_field(user.mfa_secret or "")
    if not plain_secret or not verify_totp_code(plain_secret, body.totp_code):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid TOTP verification code.")
    user.mfa_enabled = True
    append_audit_event(db, action="AUTH_MFA_ENABLED", actor_id=user.id, actor_email=user.email, commit=True)
    return {"mfa_enabled": True}


@router.get("/users")
def list_users(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR])
    return {"users": [_serialize_user(u) for u in db.query(User).order_by(User.id.asc()).all()]}


@router.post("/users")
def create_user(body: UserCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN])
    email = body.email.strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=409, detail="Email already exists.")
    if body.role not in [r.value for r in UserRole]:
        raise HTTPException(status_code=400, detail=f"Invalid role '{body.role}'.")
    nu = User(
        email=email,
        display_name=body.display_name.strip(),
        password_hash=hash_password(body.password),
        role=body.role,
        badge_id=body.badge_id,
        department=body.department,
    )
    db.add(nu)
    db.flush()
    append_audit_event(
        db, action="USER_CREATED", actor_id=user.id, actor_email=user.email,
        resource_type="user", resource_id=str(nu.id),
        event_data={"email": email, "role": body.role}, commit=True,
    )
    return _serialize_user(nu)


@router.patch("/users/{target_id}")
def update_user(target_id: int, body: UserUpdateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN])
    tu = db.query(User).filter(User.id == target_id).first()
    if not tu:
        raise HTTPException(status_code=404, detail="User not found.")
    if body.display_name is not None:
        tu.display_name = body.display_name.strip()
    if body.role is not None:
        if body.role not in [r.value for r in UserRole]:
            raise HTTPException(status_code=400, detail="Invalid role.")
        tu.role = body.role
    if body.status is not None and body.status in ("active", "disabled"):
        tu.status = body.status
    append_audit_event(
        db, action="USER_PERMISSION_UPDATED", actor_id=user.id, actor_email=user.email,
        resource_type="user", resource_id=str(tu.id),
        event_data={"role": tu.role, "status": tu.status}, commit=True,
    )
    return _serialize_user(tu)
