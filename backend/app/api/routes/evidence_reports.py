import uuid
from datetime import datetime, timezone

from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.permissions import UserRole, assert_case_access, get_accessible_case_ids, require_roles
from app.cryptography.vault import compute_merkle_root, get_crypto_manager, sha256_bytes
from app.evidence.anchor import check_onchain_anchor
from app.evidence.audit import append_audit_event, verify_audit_chain
from app.evidence.storage import retrieve_decrypted_object, store_encrypted_object, validate_upload
from app.models.entities import AuditEvent, EvidenceItem, InvestigationCase, Report, User
from app.schemas import ReportGenerateRequest
from app.services.report_generator import generate_investigation_pdf

router = APIRouter(tags=["Evidence Vault, Audit & Reports"])


@router.get("/evidence")
def list_evidence(case_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    accessible = get_accessible_case_ids(db, user)
    q = db.query(EvidenceItem)
    if case_id is not None:
        assert_case_access(db, user, case_id, write=False)
        q = q.filter(EvidenceItem.case_id == case_id)
    elif accessible is not None:
        if not accessible:
            return {"evidence": [], "merkle_root": None}
        q = q.filter(EvidenceItem.case_id.in_(list(accessible)))

    items = q.order_by(EvidenceItem.collected_at.desc()).all()
    case_map = {c.id: c.case_reference for c in db.query(InvestigationCase.id, InvestigationCase.case_reference).all()}
    user_map = {u.id: u.display_name for u in db.query(User.id, User.display_name).all()}
    merkle_root = compute_merkle_root([e.sha256_hash for e in items]) if items else None

    return {
        "total": len(items),
        "merkle_root": merkle_root,
        "signing_key_fingerprint": get_crypto_manager().key_fingerprint,
        "evidence": [
            {
                "id": e.id,
                "evidence_ref": e.evidence_ref,
                "case_id": e.case_id,
                "case_ref": case_map.get(e.case_id, f"CASE-{e.case_id}"),
                "title": e.title,
                "evidence_type": e.evidence_type,
                "original_filename": e.original_filename,
                "storage_backend": e.storage_backend,
                "size_bytes": e.size_bytes,
                "sha256_hash": e.sha256_hash,
                "signature": e.signature,
                "signing_key_fingerprint": e.signing_key_fingerprint,
                "collection_source": e.collection_source,
                "collected_by_name": user_map.get(e.collected_by, "Unknown"),
                "verification_status": e.verification_status,
                "last_verified_at": e.last_verified_at.isoformat() if e.last_verified_at else None,
                "data_provenance": e.data_provenance,
                "collected_at": e.collected_at.isoformat(),
                "manifest": e.manifest,
            }
            for e in items
        ],
    }


@router.post("/evidence/upload")
async def upload_evidence(
    case_id: int = Form(...),
    title: str = Form(...),
    evidence_type: str = Form(default="supporting_doc"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    assert_case_access(db, user, case_id, write=True)

    raw_bytes = await file.read()
    try:
        safe_name, ext = validate_upload(file.filename or "evidence.bin", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    stored = store_encrypted_object(raw_bytes, category="evidence", extension=ext)
    crypto = get_crypto_manager()
    ev_ref = f"EV-{uuid.uuid4().hex[:8].upper()}"
    manifest = {
        "evidence_ref": ev_ref,
        "case_id": case_id,
        "evidence_type": evidence_type,
        "sha256_hash": stored["sha256_hash"],
        "original_filename": safe_name,
        "collected_by": user.email,
        "collection_source": "manual_vault_upload",
    }
    sig = crypto.sign_manifest(manifest)

    ev = EvidenceItem(
        evidence_ref=ev_ref,
        case_id=case_id,
        title=title.strip(),
        evidence_type=evidence_type,
        original_filename=safe_name,
        storage_backend=stored["storage_backend"],
        file_reference=stored["file_reference"],
        content_type=file.content_type or "application/octet-stream",
        size_bytes=stored["size_bytes"],
        sha256_hash=stored["sha256_hash"],
        encryption_metadata=stored["encryption_metadata"],
        manifest=manifest,
        signature=sig,
        signing_key_fingerprint=crypto.key_fingerprint,
        collection_source="manual_vault_upload",
        collected_by=user.id,
        verification_status="INTEGRITY VERIFIED",
        last_verified_at=datetime.now(timezone.utc),
        data_provenance="INVESTIGATOR_VERIFIED",
    )
    db.add(ev)
    db.flush()
    append_audit_event(
        db, action="EVIDENCE_VAULTED", actor_id=user.id, actor_email=user.email,
        case_id=case_id, resource_type="evidence", resource_id=ev_ref,
        event_data={"sha256": stored["sha256_hash"], "filename": safe_name, "encrypted": "AES-256-GCM"},
        commit=True,
    )
    return {
        "id": ev.id,
        "evidence_ref": ev.evidence_ref,
        "sha256_hash": ev.sha256_hash,
        "signature": ev.signature,
        "verification_status": ev.verification_status,
    }


@router.post("/evidence/{evidence_id}/verify")
def verify_evidence(evidence_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    assert_case_access(db, user, ev.case_id, write=False)

    crypto = get_crypto_manager()
    file_ok = False
    file_error = ""
    recomputed_hash = None
    try:
        raw = retrieve_decrypted_object(ev.file_reference, ev.encryption_metadata or {})
        recomputed_hash = sha256_bytes(raw)
        file_ok = (recomputed_hash == ev.sha256_hash)
        if not file_ok:
            file_error = "SHA-256 digest mismatch between decrypted file and recorded evidence hash."
    except Exception as exc:
        file_error = str(exc)

    sig_ok = crypto.verify_manifest(ev.manifest or {}, ev.signature)
    chain_result = verify_audit_chain(db)

    if file_ok and sig_ok and chain_result["valid"]:
        status_label = "INTEGRITY VERIFIED"
    elif not file_ok:
        status_label = "INTEGRITY CHECK FAILED"
    elif not sig_ok:
        status_label = "SIGNATURE INVALID"
    else:
        status_label = "VERIFICATION INCOMPLETE"

    ev.verification_status = status_label
    ev.last_verified_at = datetime.now(timezone.utc)
    append_audit_event(
        db, action="EVIDENCE_VERIFIED", actor_id=user.id, actor_email=user.email,
        case_id=ev.case_id, resource_type="evidence", resource_id=ev.evidence_ref,
        event_data={"file_ok": file_ok, "signature_ok": sig_ok, "chain_ok": chain_result["valid"], "result": status_label},
        commit=True,
    )
    return {
        "evidence_ref": ev.evidence_ref,
        "status": status_label,
        "file_integrity": "INTEGRITY VERIFIED" if file_ok else "INTEGRITY CHECK FAILED",
        "signature_status": "SIGNATURE VALID" if sig_ok else "SIGNATURE INVALID",
        "audit_chain_status": chain_result["status"],
        "recorded_sha256": ev.sha256_hash,
        "recomputed_sha256": recomputed_hash,
        "signing_key_fingerprint": crypto.key_fingerprint,
        "error_detail": file_error or None,
    }


@router.get("/evidence/{evidence_id}/download")
def download_evidence(evidence_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    ev = db.query(EvidenceItem).filter(EvidenceItem.id == evidence_id).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Evidence item not found.")
    assert_case_access(db, user, ev.case_id, write=False)
    try:
        raw = retrieve_decrypted_object(ev.file_reference, ev.encryption_metadata or {})
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to decrypt evidence object: {exc}")
    append_audit_event(
        db, action="EVIDENCE_DOWNLOADED", actor_id=user.id, actor_email=user.email,
        case_id=ev.case_id, resource_type="evidence", resource_id=ev.evidence_ref, commit=True,
    )
    return Response(
        content=raw,
        media_type=ev.content_type or "application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{ev.original_filename or ev.evidence_ref}"'},
    )


@router.get("/audit/events")
def list_audit_events(limit: int = 100, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.AUDITOR])
    rows = db.query(AuditEvent).order_by(AuditEvent.sequence.desc()).limit(min(limit, 500)).all()
    return {
        "events": [
            {
                "id": r.id,
                "sequence": r.sequence,
                "actor_email": r.actor_email,
                "case_id": r.case_id,
                "action": r.action,
                "resource_type": r.resource_type,
                "resource_id": r.resource_id,
                "event_data": r.event_data,
                "previous_hash": r.previous_hash,
                "current_hash": r.current_hash,
                "signature": r.signature[:44] + "...",
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/audit/verify")
def run_audit_verify(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.AUDITOR, UserRole.INVESTIGATOR])
    return verify_audit_chain(db)


class EnvelopeEncryptRequest(BaseModel):
    plaintext: str = Field(..., min_length=1, max_length=20000)
    recipient_public_key_hex: Optional[str] = None


class EnvelopeDecryptRequest(BaseModel):
    envelope: Dict[str, Any]


class VerifySignatureRequest(BaseModel):
    manifest: Dict[str, Any]
    signature_b64: str


@router.get("/audit/anchor-status")
def audit_anchor_status(
    hash: Optional[str] = None,
    _user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Checks the deployed Ethereum Sepolia TraceChainAnchor contract (read-only)."""
    chain = verify_audit_chain(db)
    target_hash = hash or chain["head_hash"]
    onchain = check_onchain_anchor(target_hash)
    onchain["local_head_hash"] = f"0x{chain['head_hash']}"
    onchain["local_total_events"] = chain["total_events"]
    onchain["local_chain_valid"] = chain["valid"]
    return onchain


@router.get("/security/public-keys")
def get_public_keys(_user: User = Depends(get_current_user)):
    """Publishes Ed25519 signing & X25519 encryption public keys + SHA-256 fingerprints (never private keys)."""
    return get_crypto_manager().public_key_bundle()


@router.post("/security/envelope/encrypt")
def encrypt_envelope(body: EnvelopeEncryptRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Hybrid public-key encryption: Ephemeral X25519 ECDH -> HKDF-SHA256 -> AES-256-GCM + Ed25519 signature."""
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    crypto = get_crypto_manager()
    try:
        envelope = crypto.seal_for_public_key(body.plaintext.encode("utf-8"), body.recipient_public_key_hex)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Public-key encryption failed: {exc}")
    append_audit_event(
        db, action="CRYPTO_ENVELOPE_ENCRYPTED", actor_id=user.id, actor_email=user.email,
        resource_type="crypto", resource_id=envelope["recipient_fingerprint"],
        event_data={"scheme": envelope["scheme"], "plaintext_sha256": envelope["plaintext_sha256"]},
        commit=True,
    )
    return {"envelope": envelope}


@router.post("/security/envelope/decrypt")
def decrypt_envelope(body: EnvelopeDecryptRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Decrypts an X25519 envelope using the server's private key and verifies Ed25519 signature + SHA-256."""
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    crypto = get_crypto_manager()
    try:
        plaintext_bytes, sig_ok = crypto.open_with_private_key(body.envelope)
    except Exception as exc:
        append_audit_event(
            db, action="CRYPTO_ENVELOPE_DECRYPT_FAILED", actor_id=user.id, actor_email=user.email,
            resource_type="crypto", event_data={"error": str(exc)[:180]}, commit=True,
        )
        raise HTTPException(status_code=400, detail=str(exc))
    append_audit_event(
        db, action="CRYPTO_ENVELOPE_DECRYPTED", actor_id=user.id, actor_email=user.email,
        resource_type="crypto", event_data={"signature_valid": sig_ok}, commit=True,
    )
    return {
        "plaintext": plaintext_bytes.decode("utf-8"),
        "sha256_verified": True,
        "signature_status": "SIGNATURE VALID" if sig_ok else "SIGNATURE INVALID",
    }


@router.post("/security/verify-signature")
def verify_signature(body: VerifySignatureRequest, _user: User = Depends(get_current_user)):
    ok = get_crypto_manager().verify_manifest(body.manifest, body.signature_b64)
    return {
        "valid": ok,
        "status": "SIGNATURE VALID" if ok else "SIGNATURE INVALID",
        "signing_key_fingerprint": get_crypto_manager().key_fingerprint,
    }


@router.get("/reports")
def list_reports(case_id: int | None = None, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    accessible = get_accessible_case_ids(db, user)
    q = db.query(Report)
    if case_id is not None:
        assert_case_access(db, user, case_id, write=False)
        q = q.filter(Report.case_id == case_id)
    elif accessible is not None:
        if not accessible:
            return {"reports": []}
        q = q.filter(Report.case_id.in_(list(accessible)))
    rows = q.order_by(Report.created_at.desc()).all()
    case_map = {c.id: c.case_reference for c in db.query(InvestigationCase.id, InvestigationCase.case_reference).all()}
    user_map = {u.id: u.display_name for u in db.query(User.id, User.display_name).all()}
    return {
        "reports": [
            {
                "id": r.id,
                "report_ref": r.report_ref,
                "case_id": r.case_id,
                "case_ref": case_map.get(r.case_id, f"CASE-{r.case_id}"),
                "title": r.title,
                "status": r.status,
                "sha256_hash": r.sha256_hash,
                "signature": r.signature[:44] + "...",
                "generated_by_name": user_map.get(r.generated_by, "Unknown"),
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]
    }


@router.post("/reports/generate")
def generate_report(body: ReportGenerateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    case = assert_case_access(db, user, body.case_id, write=False)
    report_ref = f"RPT-{uuid.uuid4().hex[:8].upper()}"
    pdf_bytes = generate_investigation_pdf(db, case, user, report_ref)
    stored = store_encrypted_object(pdf_bytes, category="reports", extension=".pdf")
    crypto = get_crypto_manager()
    manifest = {
        "report_ref": report_ref,
        "case_reference": case.case_reference,
        "sha256_hash": stored["sha256_hash"],
        "generated_by": user.email,
    }
    sig = crypto.sign_manifest(manifest)

    rpt = Report(
        report_ref=report_ref,
        case_id=case.id,
        title=body.title or f"Forensic Investigation Report — {case.case_reference}",
        status="DRAFT",
        file_reference=stored["file_reference"],
        sha256_hash=stored["sha256_hash"],
        signature=sig,
        generated_by=user.id,
    )
    db.add(rpt)

    # Vault PDF report as EvidenceItem too
    ev_ref = f"EV-{uuid.uuid4().hex[:8].upper()}"
    db.add(EvidenceItem(
        evidence_ref=ev_ref,
        case_id=case.id,
        title=f"Generated Forensic PDF Report ({report_ref})",
        evidence_type="report_pdf",
        original_filename=f"{report_ref}.pdf",
        storage_backend=stored["storage_backend"],
        file_reference=stored["file_reference"],
        content_type="application/pdf",
        size_bytes=stored["size_bytes"],
        sha256_hash=stored["sha256_hash"],
        encryption_metadata=stored["encryption_metadata"],
        manifest=manifest,
        signature=sig,
        signing_key_fingerprint=crypto.key_fingerprint,
        collection_source="tracechain_report_generator",
        collected_by=user.id,
        verification_status="INTEGRITY VERIFIED",
        last_verified_at=datetime.now(timezone.utc),
        data_provenance=case.data_provenance,
    ))
    db.flush()
    append_audit_event(
        db, action="REPORT_GENERATED", actor_id=user.id, actor_email=user.email,
        case_id=case.id, resource_type="report", resource_id=report_ref,
        event_data={"sha256": stored["sha256_hash"], "evidence_ref": ev_ref}, commit=True,
    )
    return {
        "id": rpt.id,
        "report_ref": report_ref,
        "sha256_hash": rpt.sha256_hash,
        "evidence_ref": ev_ref,
        "status": rpt.status,
    }


@router.get("/reports/{report_id}/download")
def download_report(report_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rpt = db.query(Report).filter(Report.id == report_id).first()
    if not rpt:
        raise HTTPException(status_code=404, detail="Report not found.")
    assert_case_access(db, user, rpt.case_id, write=False)
    ev = db.query(EvidenceItem).filter(EvidenceItem.file_reference == rpt.file_reference).first()
    if not ev:
        raise HTTPException(status_code=404, detail="Report encryption metadata missing.")
    raw = retrieve_decrypted_object(rpt.file_reference, ev.encryption_metadata or {})
    append_audit_event(
        db, action="REPORT_DOWNLOADED", actor_id=user.id, actor_email=user.email,
        case_id=rpt.case_id, resource_type="report", resource_id=rpt.report_ref, commit=True,
    )
    return Response(
        content=raw,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{rpt.report_ref}.pdf"'},
    )
