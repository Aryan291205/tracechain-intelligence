import uuid
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.blockchain.registry import get_adapter_registry
from app.core.database import get_db
from app.core.permissions import UserRole, assert_case_access, get_accessible_case_ids, require_roles
from app.cryptography.vault import get_crypto_manager
from app.evidence.audit import append_audit_event
from app.evidence.storage import store_encrypted_object, validate_upload
from app.models.entities import CaseAssignment, Complaint, EvidenceItem, InvestigationCase, User, Wallet
from app.nlp.extractor import extract_complaint_intelligence, extract_text_from_file
from app.rag.service import chunk_and_index_document
from app.schemas import ComplaintConfirmRequest, ComplaintTextRequest

router = APIRouter(tags=["Complaint Intelligence"])


@router.get("/complaints")
def list_complaints(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    accessible = get_accessible_case_ids(db, user)
    q = db.query(Complaint)
    if accessible is not None:
        if not accessible:
            q = q.filter(Complaint.uploaded_by == user.id)
        else:
            q = q.filter((Complaint.case_id.in_(list(accessible))) | (Complaint.uploaded_by == user.id))
    rows = q.order_by(Complaint.created_at.desc()).all()
    return {
        "complaints": [
            {
                "id": c.id,
                "external_reference": c.external_reference,
                "source": c.source,
                "case_id": c.case_id,
                "original_filename": c.original_filename,
                "sha256_hash": c.sha256_hash,
                "processing_status": c.processing_status,
                "extracted_data": c.extracted_data,
                "confirmed_data": c.confirmed_data,
                "ocr_used": c.ocr_used,
                "data_provenance": c.data_provenance,
                "created_at": c.created_at.isoformat(),
            }
            for c in rows
        ]
    }


@router.post("/complaints/upload")
async def upload_complaint_document(
    file: UploadFile = File(...),
    case_id: int | None = Form(default=None),
    external_reference: str | None = Form(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    if case_id is not None:
        assert_case_access(db, user, case_id, write=True)

    raw_bytes = await file.read()
    try:
        safe_name, ext = validate_upload(file.filename or "complaint.txt", raw_bytes)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    stored = store_encrypted_object(raw_bytes, category="complaints", extension=ext)
    text, pages, ocr_used, ocr_notice = extract_text_from_file(raw_bytes, ext)
    extracted = extract_complaint_intelligence(text, pages=pages)
    if ocr_notice:
        extracted["extraction_notice"] = ocr_notice

    comp = Complaint(
        external_reference=external_reference or (extracted["complaint_references"][0] if extracted["complaint_references"] else None),
        source="document_upload",
        case_id=case_id,
        uploaded_by=user.id,
        original_filename=safe_name,
        document_reference=stored["file_reference"],
        sha256_hash=stored["sha256_hash"],
        raw_text=text[:30000],
        extracted_data=extracted,
        processing_status="EXTRACTED_PENDING_CONFIRMATION",
        ocr_used=ocr_used,
        data_provenance="INVESTIGATOR_VERIFIED",
    )
    db.add(comp)
    db.flush()

    # If attached to a case, automatically vault as cryptographically signed EvidenceItem + index for RAG
    evidence_ref = None
    if case_id is not None:
        crypto = get_crypto_manager()
        ev_ref = f"EV-{uuid.uuid4().hex[:8].upper()}"
        manifest = {
            "evidence_ref": ev_ref,
            "case_id": case_id,
            "evidence_type": "complaint_doc",
            "sha256_hash": stored["sha256_hash"],
            "original_filename": safe_name,
            "collected_by": user.email,
            "collection_source": "complaint_upload",
        }
        sig = crypto.sign_manifest(manifest)
        ev = EvidenceItem(
            evidence_ref=ev_ref,
            case_id=case_id,
            title=f"Complaint Document: {safe_name}",
            evidence_type="complaint_doc",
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
            collection_source="complaint_upload",
            collected_by=user.id,
            verification_status="INTEGRITY VERIFIED",
            data_provenance="INVESTIGATOR_VERIFIED",
        )
        db.add(ev)
        evidence_ref = ev_ref
        if text.strip():
            chunk_and_index_document(
                db,
                document_id=f"complaint-{comp.id}",
                document_title=safe_name,
                text=text,
                case_id=case_id,
                access_scope="case",
                source_type="complaint_doc",
            )

    append_audit_event(
        db, action="COMPLAINT_UPLOADED", actor_id=user.id, actor_email=user.email,
        case_id=case_id, resource_type="complaint", resource_id=str(comp.id),
        event_data={"filename": safe_name, "sha256": stored["sha256_hash"], "evidence_ref": evidence_ref},
        commit=True,
    )

    return {
        "complaint_id": comp.id,
        "original_filename": safe_name,
        "sha256_hash": stored["sha256_hash"],
        "evidence_ref": evidence_ref,
        "processing_status": comp.processing_status,
        "extracted_data": extracted,
        "ocr_used": ocr_used,
    }


@router.post("/complaints/extract-text")
def extract_complaint_text(body: ComplaintTextRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR, UserRole.FORENSIC_ANALYST])
    if body.case_id is not None:
        assert_case_access(db, user, body.case_id, write=True)

    extracted = extract_complaint_intelligence(body.text)
    raw_bytes = body.text.encode("utf-8")
    stored = store_encrypted_object(raw_bytes, category="complaints", extension=".txt")
    comp = Complaint(
        external_reference=body.external_reference or (extracted["complaint_references"][0] if extracted["complaint_references"] else None),
        source="text_intake",
        case_id=body.case_id,
        uploaded_by=user.id,
        original_filename="complaint_text.txt",
        document_reference=stored["file_reference"],
        sha256_hash=stored["sha256_hash"],
        raw_text=body.text[:30000],
        extracted_data=extracted,
        processing_status="EXTRACTED_PENDING_CONFIRMATION",
        data_provenance="INVESTIGATOR_VERIFIED",
    )
    db.add(comp)
    db.flush()
    if body.case_id is not None:
        chunk_and_index_document(
            db, document_id=f"complaint-{comp.id}",
            document_title=f"Complaint #{comp.id}", text=body.text,
            case_id=body.case_id, access_scope="case", source_type="complaint_doc",
        )
    append_audit_event(
        db, action="COMPLAINT_TEXT_EXTRACTED", actor_id=user.id, actor_email=user.email,
        case_id=body.case_id, resource_type="complaint", resource_id=str(comp.id),
        event_data={"wallets_found": len(extracted["wallets"])}, commit=True,
    )
    return {
        "complaint_id": comp.id,
        "sha256_hash": stored["sha256_hash"],
        "processing_status": comp.processing_status,
        "extracted_data": extracted,
    }


@router.post("/complaints/{complaint_id}/confirm-extraction")
def confirm_extraction(
    complaint_id: int,
    body: ComplaintConfirmRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    require_roles(user.role, [UserRole.SYSTEM_ADMIN, UserRole.SENIOR_INVESTIGATOR, UserRole.INVESTIGATOR])
    comp = db.query(Complaint).filter(Complaint.id == complaint_id).first()
    if not comp:
        raise HTTPException(status_code=404, detail="Complaint not found.")

    target_case_id = body.case_id or comp.case_id
    if body.create_new_case:
        ref = f"TRC-2026-{uuid.uuid4().hex[:6].upper()}"
        new_case = InvestigationCase(
            case_reference=ref,
            title=body.case_title or f"{body.fraud_category or comp.extracted_data.get('fraud_category', 'Crypto Fraud')} Investigation",
            description=comp.raw_text[:1000],
            fraud_category=body.fraud_category or comp.extracted_data.get("fraud_category"),
            estimated_loss_display=body.estimated_loss_display or ((comp.extracted_data.get("amounts_mentioned") or [None])[0]),
            status="UNDER_INVESTIGATION",
            priority="HIGH",
            data_provenance="INVESTIGATOR_VERIFIED",
            created_by=user.id,
            assigned_to=user.id,
        )
        db.add(new_case)
        db.flush()
        db.add(CaseAssignment(case_id=new_case.id, user_id=user.id, assigned_by=user.id))
        target_case_id = new_case.id
        comp.case_id = target_case_id
        if comp.raw_text.strip():
            chunk_and_index_document(
                db, document_id=f"complaint-{comp.id}",
                document_title=comp.original_filename or f"Complaint #{comp.id}",
                text=comp.raw_text, case_id=target_case_id, access_scope="case",
            )
    elif target_case_id is not None:
        assert_case_access(db, user, target_case_id, write=True)
        comp.case_id = target_case_id

    # Register confirmed valid wallets
    registry = get_adapter_registry()
    attached_wallets = []
    for w in body.confirmed_wallets:
        addr = str(w.get("address", "")).strip()
        net = str(w.get("network", "")).strip().lower()
        if not addr or not net:
            continue
        vres = registry.get(net).validate_address(addr)
        if not vres.valid:
            continue
        existing = db.query(Wallet).filter(Wallet.network == net, Wallet.canonical_address == vres.canonical_address).first()
        if not existing:
            existing = Wallet(
                address=vres.address,
                canonical_address=vres.canonical_address,
                network=net,
                case_id=target_case_id,
                role_hint=w.get("role_hint", "suspect"),
                data_provenance="INVESTIGATOR_VERIFIED",
            )
            db.add(existing)
            db.flush()
        attached_wallets.append({"id": existing.id, "address": existing.address, "network": existing.network})

    comp.confirmed_data = {
        "case_id": target_case_id,
        "wallets": attached_wallets,
        "fraud_category": body.fraud_category or comp.extracted_data.get("fraud_category"),
        "confirmed_by": user.email,
    }
    comp.processing_status = "CONFIRMED"
    append_audit_event(
        db, action="COMPLAINT_EXTRACTION_CONFIRMED", actor_id=user.id, actor_email=user.email,
        case_id=target_case_id, resource_type="complaint", resource_id=str(comp.id),
        event_data={"attached_wallets": len(attached_wallets)}, commit=True,
    )
    return {
        "complaint_id": comp.id,
        "case_id": target_case_id,
        "processing_status": comp.processing_status,
        "attached_wallets": attached_wallets,
    }
