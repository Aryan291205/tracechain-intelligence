from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship
from app.core.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    keycloak_subject = Column(String(128), unique=True, nullable=True, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    display_name = Column(String(150), nullable=False)
    badge_id = Column(String(64), nullable=True)
    department = Column(String(150), nullable=True)
    role = Column(String(50), nullable=False, default="investigator")
    password_hash = Column(String(255), nullable=True)
    mfa_enabled = Column(Boolean, default=False, nullable=False)
    mfa_secret = Column(String(128), nullable=True)
    status = Column(String(32), default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_login_at = Column(DateTime(timezone=True), nullable=True)


class RefreshToken(Base):
    __tablename__ = "refresh_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    token_hash = Column(String(128), unique=True, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class InvestigationCase(Base):
    __tablename__ = "investigation_cases"

    id = Column(Integer, primary_key=True, index=True)
    case_reference = Column(String(64), unique=True, nullable=False, index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, default="", nullable=False)
    fraud_category = Column(String(100), nullable=True)
    estimated_loss_display = Column(String(100), nullable=True)
    status = Column(String(32), default="NEW", nullable=False, index=True)
    priority = Column(String(24), default="HIGH", nullable=False)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    assigned_to = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)

    notes = relationship("CaseNote", back_populates="case", cascade="all, delete-orphan")
    assignments = relationship("CaseAssignment", back_populates="case", cascade="all, delete-orphan")


class CaseAssignment(Base):
    __tablename__ = "case_assignments"
    __table_args__ = (UniqueConstraint("case_id", "user_id", name="uq_case_user_assignment"),)

    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    assigned_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    case = relationship("InvestigationCase", back_populates="assignments")


class CaseNote(Base):
    __tablename__ = "case_notes"

    id = Column(Integer, primary_key=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    author_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    content = Column(Text, nullable=False)
    note_type = Column(String(32), default="observation", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)

    case = relationship("InvestigationCase", back_populates="notes")


class Complaint(Base):
    __tablename__ = "complaints"

    id = Column(Integer, primary_key=True, index=True)
    external_reference = Column(String(128), nullable=True, index=True)
    source = Column(String(64), default="manual_upload", nullable=False)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    original_filename = Column(String(255), nullable=True)
    document_reference = Column(String(255), nullable=True)
    sha256_hash = Column(String(64), nullable=True)
    raw_text = Column(Text, default="", nullable=False)
    extracted_data = Column(JSON, default=dict, nullable=False)
    confirmed_data = Column(JSON, nullable=True)
    processing_status = Column(String(32), default="PENDING", nullable=False)
    ocr_used = Column(Boolean, default=False, nullable=False)
    data_provenance = Column(String(40), default="INVESTIGATOR_VERIFIED", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Wallet(Base):
    __tablename__ = "wallets"
    __table_args__ = (UniqueConstraint("network", "canonical_address", name="uq_wallet_network_addr"),)

    id = Column(Integer, primary_key=True, index=True)
    address = Column(String(128), nullable=False, index=True)
    canonical_address = Column(String(128), nullable=False, index=True)
    network = Column(String(32), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    role_hint = Column(String(48), nullable=True)  # victim, suspect, intermediary, vasp, bridge, unknown
    first_observed_at = Column(DateTime(timezone=True), nullable=True)
    last_observed_at = Column(DateTime(timezone=True), nullable=True)
    total_incoming = Column(Float, default=0.0, nullable=False)
    total_outgoing = Column(Float, default=0.0, nullable=False)
    incoming_tx_count = Column(Integer, default=0, nullable=False)
    outgoing_tx_count = Column(Integer, default=0, nullable=False)
    unique_counterparties = Column(Integer, default=0, nullable=False)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    provider = Column(String(64), nullable=True)
    coverage_status = Column(String(40), default="OK", nullable=False)
    last_analyzed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Transaction(Base):
    __tablename__ = "transactions"
    __table_args__ = (
        UniqueConstraint("network", "transaction_hash", "log_index", name="uq_tx_network_hash_log"),
        Index("ix_tx_from_to_net", "network", "from_address", "to_address"),
    )

    id = Column(Integer, primary_key=True, index=True)
    transaction_hash = Column(String(128), nullable=False, index=True)
    log_index = Column(Integer, default=0, nullable=False)
    network = Column(String(32), nullable=False, index=True)
    chain_id = Column(String(32), nullable=True)
    block_number = Column(Integer, nullable=True, index=True)
    timestamp = Column(DateTime(timezone=True), nullable=True, index=True)
    from_address = Column(String(128), nullable=False, index=True)
    to_address = Column(String(128), nullable=False, index=True)
    asset_symbol = Column(String(32), nullable=False)
    asset_contract = Column(String(128), nullable=True)
    amount = Column(Float, nullable=False)
    amount_raw = Column(String(128), nullable=True)
    fee = Column(Float, nullable=True)
    transaction_type = Column(String(40), default="native_transfer", nullable=False)
    transaction_status = Column(String(32), default="confirmed", nullable=False)
    provider = Column(String(64), nullable=False)
    adapter_version = Column(String(24), default="1.0.0", nullable=False)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    raw_data = Column(JSON, nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class VASP(Base):
    __tablename__ = "vasps"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), unique=True, nullable=False, index=True)
    category = Column(String(64), nullable=False)  # Exchange, Custodial, Bridge, DEX, Mixer, Payment
    jurisdiction = Column(String(100), nullable=True)
    fiu_ind_status = Column(String(64), nullable=True)
    description = Column(Text, default="", nullable=False)
    lawful_disclosure_contact = Column(String(255), nullable=True)
    status = Column(String(32), default="active", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class VASPAddressLabel(Base):
    __tablename__ = "vasp_address_labels"
    __table_args__ = (UniqueConstraint("network", "canonical_address", name="uq_vasp_label_net_addr"),)

    id = Column(Integer, primary_key=True, index=True)
    vasp_id = Column(Integer, ForeignKey("vasps.id", ondelete="CASCADE"), nullable=False, index=True)
    wallet_address = Column(String(128), nullable=False, index=True)
    canonical_address = Column(String(128), nullable=False, index=True)
    network = Column(String(32), nullable=False, index=True)
    address_type = Column(String(64), nullable=False)  # hot_wallet, deposit_wallet, cold_wallet, bridge_contract
    associated_service = Column(String(150), nullable=True)
    source = Column(String(128), nullable=False)
    source_reference = Column(String(500), nullable=True)
    verification_status = Column(String(40), default="PROBABLE", nullable=False)  # VERIFIED | STRONGLY_SUPPORTED | PROBABLE | UNKNOWN
    confidence_basis = Column(Text, default="", nullable=False)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    collected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    last_verified_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    notes = Column(Text, default="", nullable=False)
    revision_history = Column(JSON, default=list, nullable=False)

    vasp = relationship("VASP")


class AttributionFinding(Base):
    __tablename__ = "attribution_findings"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True, index=True)
    wallet_id = Column(Integer, ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True)
    vasp_id = Column(Integer, ForeignKey("vasps.id", ondelete="SET NULL"), nullable=True)
    label_id = Column(Integer, ForeignKey("vasp_address_labels.id", ondelete="SET NULL"), nullable=True)
    transaction_hash = Column(String(128), nullable=True)
    hop_distance = Column(Integer, default=0, nullable=False)
    attribution_status = Column(String(40), nullable=False)  # VERIFIED | STRONGLY_SUPPORTED | PROBABLE | UNKNOWN
    explanation = Column(Text, nullable=False)
    supporting_evidence = Column(JSON, default=list, nullable=False)
    limitations = Column(JSON, default=list, nullable=False)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class CrossChainCorrelation(Base):
    __tablename__ = "cross_chain_correlations"

    id = Column(Integer, primary_key=True, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True, index=True)
    bridge_protocol = Column(String(100), nullable=False)
    source_network = Column(String(32), nullable=False)
    source_tx_hash = Column(String(128), nullable=False)
    source_address = Column(String(128), nullable=False)
    source_asset = Column(String(32), nullable=False)
    source_amount = Column(Float, nullable=False)
    source_timestamp = Column(DateTime(timezone=True), nullable=True)
    destination_network = Column(String(32), nullable=False)
    destination_tx_hash = Column(String(128), nullable=True)
    destination_address = Column(String(128), nullable=True)
    destination_asset = Column(String(32), nullable=True)
    destination_amount = Column(Float, nullable=True)
    destination_timestamp = Column(DateTime(timezone=True), nullable=True)
    protocol_message_id = Column(String(128), nullable=True)
    correlation_status = Column(String(32), default="PROBABLE", nullable=False)  # CONFIRMED | PROBABLE | UNRESOLVED
    signals = Column(JSON, default=list, nullable=False)
    limitations = Column(JSON, default=list, nullable=False)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class CrossComplaintLink(Base):
    __tablename__ = "cross_complaint_links"
    __table_args__ = (
        UniqueConstraint(
            "source_case_id", "target_case_id", "relationship_type", "shared_identifier",
            name="uq_cross_complaint_link",
        ),
    )

    id = Column(Integer, primary_key=True, index=True)
    source_case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    target_case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    relationship_type = Column(String(64), nullable=False)
    shared_identifier = Column(String(160), nullable=False)
    network = Column(String(32), nullable=True)
    supporting_tx_hashes = Column(JSON, default=list, nullable=False)
    explanation = Column(Text, nullable=False)
    verification_status = Column(String(32), default="PENDING_REVIEW", nullable=False)  # PENDING_REVIEW | CONFIRMED | DISMISSED
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class MLAssessment(Base):
    __tablename__ = "ml_assessments"

    id = Column(Integer, primary_key=True, index=True)
    wallet_id = Column(Integer, ForeignKey("wallets.id", ondelete="CASCADE"), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    model_name = Column(String(80), nullable=False)
    model_version = Column(String(32), nullable=False)
    is_experimental = Column(Boolean, default=True, nullable=False)
    anomaly_score = Column(Float, nullable=False)  # 0..100 normalized priority index
    risk_tier = Column(String(32), nullable=False)  # LOW | ELEVATED | HIGH_REVIEW_PRIORITY
    decision_label = Column(String(120), nullable=False)
    features = Column(JSON, default=dict, nullable=False)
    feature_contributions = Column(JSON, default=list, nullable=False)
    typologies_detected = Column(JSON, default=list, nullable=False)
    limitations = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class EvidenceItem(Base):
    __tablename__ = "evidence_items"

    id = Column(Integer, primary_key=True, index=True)
    evidence_ref = Column(String(64), unique=True, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    evidence_type = Column(String(64), nullable=False)  # complaint_doc, tx_snapshot, graph_snapshot, report_pdf, disclosure
    original_filename = Column(String(255), nullable=True)
    storage_backend = Column(String(32), default="local", nullable=False)
    file_reference = Column(String(500), nullable=False)
    content_type = Column(String(128), default="application/octet-stream", nullable=False)
    size_bytes = Column(Integer, default=0, nullable=False)
    sha256_hash = Column(String(64), nullable=False, index=True)
    encryption_metadata = Column(JSON, default=dict, nullable=False)
    manifest = Column(JSON, default=dict, nullable=False)
    signature = Column(Text, nullable=False)
    signing_key_fingerprint = Column(String(64), nullable=False)
    collection_source = Column(String(128), nullable=False)
    collected_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    verification_status = Column(String(40), default="PENDING_VERIFICATION", nullable=False)
    last_verified_at = Column(DateTime(timezone=True), nullable=True)
    data_provenance = Column(String(40), default="DEMO_DATA", nullable=False)
    collected_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id = Column(Integer, primary_key=True, index=True)
    sequence = Column(Integer, unique=True, nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_email = Column(String(255), nullable=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(64), nullable=True)
    resource_id = Column(String(128), nullable=True)
    event_data = Column(JSON, default=dict, nullable=False)
    previous_hash = Column(String(64), nullable=False)
    current_hash = Column(String(64), unique=True, nullable=False, index=True)
    signature = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class DocumentChunk(Base):
    __tablename__ = "document_chunks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String(128), nullable=False, index=True)
    document_title = Column(String(255), nullable=False)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=True, index=True)
    access_scope = Column(String(32), default="case", nullable=False, index=True)  # global_policy | case
    page_reference = Column(String(64), default="p.1", nullable=False)
    section = Column(String(128), default="General", nullable=False)
    chunk_text = Column(Text, nullable=False)
    embedding_json = Column(JSON, nullable=True)
    source_type = Column(String(64), default="guideline", nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class IntegrationRecord(Base):
    __tablename__ = "integration_records"

    id = Column(Integer, primary_key=True, index=True)
    integration_type = Column(String(48), nullable=False, index=True)  # ncrp | sahyog | samanvaya | external_intel
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True, index=True)
    external_reference = Column(String(128), nullable=False, index=True)
    direction = Column(String(24), default="outbound_draft", nullable=False)  # inbound | outbound_draft | sync
    status = Column(String(48), nullable=False)  # DEMO_DRAFT | PENDING_APPROVAL | APPROVED_SIMULATED | SYNCED_DEMO | FAILED
    mode = Column(String(32), default="DEMO_MODE", nullable=False)
    source = Column(String(128), nullable=False)
    payload = Column(JSON, default=dict, nullable=False)
    response_metadata = Column(JSON, default=dict, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    approved_at = Column(DateTime(timezone=True), nullable=True)
    retrieved_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class Report(Base):
    __tablename__ = "reports"

    id = Column(Integer, primary_key=True, index=True)
    report_ref = Column(String(64), unique=True, nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False)
    status = Column(String(32), default="DRAFT", nullable=False)  # DRAFT | APPROVED
    file_reference = Column(String(500), nullable=False)
    sha256_hash = Column(String(64), nullable=False)
    signature = Column(Text, nullable=False)
    generated_by = Column(Integer, ForeignKey("users.id"), nullable=False)
    approved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)


class BackgroundJob(Base):
    __tablename__ = "background_jobs"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(String(64), unique=True, nullable=False, index=True)
    job_type = Column(String(64), nullable=False, index=True)
    case_id = Column(Integer, ForeignKey("investigation_cases.id", ondelete="SET NULL"), nullable=True)
    status = Column(String(24), default="QUEUED", nullable=False, index=True)  # QUEUED | RUNNING | COMPLETED | FAILED
    progress = Column(Integer, default=0, nullable=False)
    message = Column(String(255), default="", nullable=False)
    result_data = Column(JSON, nullable=True)
    error_detail = Column(Text, nullable=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False)
