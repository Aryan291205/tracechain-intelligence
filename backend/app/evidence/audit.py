from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.cryptography.vault import canonical_json_bytes, get_crypto_manager, sha256_bytes
from app.models.entities import AuditEvent

GENESIS_HASH = "0" * 64


def _compute_entry_hash(
    sequence: int,
    created_iso: str,
    actor_email: str,
    action: str,
    case_id: Optional[int],
    resource_type: Optional[str],
    resource_id: Optional[str],
    event_data: Dict[str, Any],
    previous_hash: str,
) -> str:
    payload = {
        "sequence": sequence,
        "created_at": created_iso,
        "actor_email": actor_email or "system",
        "action": action,
        "case_id": case_id,
        "resource_type": resource_type,
        "resource_id": resource_id,
        "event_data": event_data,
        "previous_hash": previous_hash,
    }
    return sha256_bytes(canonical_json_bytes(payload))


def append_audit_event(
    db: Session,
    *,
    action: str,
    actor_id: Optional[int] = None,
    actor_email: Optional[str] = None,
    case_id: Optional[int] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    event_data: Optional[Dict[str, Any]] = None,
    commit: bool = False,
) -> AuditEvent:
    """Appends an Ed25519-signed, hash-chained audit record to the ledger."""
    # Never persist credentials or bearer tokens in audit payloads
    safe_data = dict(event_data or {})
    for forbidden in ("password", "token", "access_token", "refresh_token", "secret", "api_key"):
        if forbidden in safe_data:
            safe_data[forbidden] = "[REDACTED]"

    last = db.query(AuditEvent).order_by(AuditEvent.sequence.desc()).first()
    next_seq = (last.sequence + 1) if last else 1
    prev_hash = last.current_hash if last else GENESIS_HASH
    now = datetime.now(timezone.utc).replace(microsecond=0)
    now_iso = now.isoformat()

    current_hash = _compute_entry_hash(
        sequence=next_seq,
        created_iso=now_iso,
        actor_email=actor_email or "system",
        action=action,
        case_id=case_id,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        event_data=safe_data,
        previous_hash=prev_hash,
    )

    crypto = get_crypto_manager()
    signature = crypto.sign_manifest({
        "sequence": next_seq,
        "current_hash": current_hash,
        "previous_hash": prev_hash,
    })

    evt = AuditEvent(
        sequence=next_seq,
        actor_id=actor_id,
        actor_email=actor_email or "system",
        case_id=case_id,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id) if resource_id is not None else None,
        event_data=safe_data,
        previous_hash=prev_hash,
        current_hash=current_hash,
        signature=signature,
        created_at=now,
    )
    db.add(evt)
    db.flush()
    if commit:
        db.commit()
        db.refresh(evt)
    return evt


def verify_audit_chain(db: Session) -> Dict[str, Any]:
    """Verifies every sequence number, previous_hash link, SHA-256 hash, and Ed25519 signature."""
    events: List[AuditEvent] = db.query(AuditEvent).order_by(AuditEvent.sequence.asc()).all()
    crypto = get_crypto_manager()
    issues: List[Dict[str, Any]] = []
    expected_prev = GENESIS_HASH
    expected_seq = 1

    for ev in events:
        if ev.sequence != expected_seq:
            issues.append({
                "sequence": ev.sequence,
                "error": f"Sequence gap or reorder detected (expected {expected_seq}, got {ev.sequence}).",
            })

        if ev.previous_hash != expected_prev:
            issues.append({
                "sequence": ev.sequence,
                "error": "Broken hash link: previous_hash does not match preceding event.",
            })

        ts = ev.created_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        recomputed = _compute_entry_hash(
            sequence=ev.sequence,
            created_iso=ts.replace(microsecond=0).isoformat(),
            actor_email=ev.actor_email or "system",
            action=ev.action,
            case_id=ev.case_id,
            resource_type=ev.resource_type,
            resource_id=ev.resource_id,
            event_data=ev.event_data or {},
            previous_hash=ev.previous_hash,
        )
        if recomputed != ev.current_hash:
            issues.append({
                "sequence": ev.sequence,
                "error": "Content hash mismatch: record payload appears modified.",
            })

        sig_ok = crypto.verify_manifest(
            {
                "sequence": ev.sequence,
                "current_hash": ev.current_hash,
                "previous_hash": ev.previous_hash,
            },
            ev.signature,
        )
        if not sig_ok:
            issues.append({
                "sequence": ev.sequence,
                "error": "Ed25519 signature invalid.",
            })

        expected_prev = ev.current_hash
        expected_seq = ev.sequence + 1

    return {
        "status": "AUDIT CHAIN VALID" if not issues else "INTEGRITY CHECK FAILED",
        "valid": len(issues) == 0,
        "total_events": len(events),
        "head_hash": events[-1].current_hash if events else GENESIS_HASH,
        "signing_key_fingerprint": crypto.key_fingerprint,
        "issues": issues,
        "limitation": (
            "A hash chain detects retroactive modification, deletion, or reordering. "
            "Production deployments must store signing keys in Vault/HSM and anchor periodic signed checkpoints externally."
        ),
    }
