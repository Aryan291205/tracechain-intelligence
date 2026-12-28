"""Pydantic request/response schemas."""
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=255)
    totp_code: Optional[str] = None


class RefreshRequest(BaseModel):
    refresh_token: str


class MFAVerifyRequest(BaseModel):
    totp_code: str = Field(..., min_length=6, max_length=8)


class UserCreateRequest(BaseModel):
    email: str
    display_name: str
    password: str = Field(..., min_length=8)
    role: str = "investigator"
    badge_id: Optional[str] = None
    department: Optional[str] = None


class UserUpdateRequest(BaseModel):
    display_name: Optional[str] = None
    role: Optional[str] = None
    status: Optional[str] = None


class CaseCreateRequest(BaseModel):
    title: str = Field(..., min_length=3, max_length=255)
    description: str = ""
    fraud_category: Optional[str] = None
    estimated_loss_display: Optional[str] = None
    priority: str = "HIGH"
    assigned_to: Optional[int] = None


class CaseUpdateRequest(BaseModel):
    title: Optional[str] = None
    description: Optional[str] = None
    fraud_category: Optional[str] = None
    status: Optional[str] = None
    priority: Optional[str] = None


class CaseAssignRequest(BaseModel):
    user_id: int


class CaseNoteRequest(BaseModel):
    content: str = Field(..., min_length=2, max_length=4000)
    note_type: str = "observation"


class ComplaintTextRequest(BaseModel):
    text: str = Field(..., min_length=5, max_length=40000)
    external_reference: Optional[str] = None
    case_id: Optional[int] = None


class ComplaintConfirmRequest(BaseModel):
    case_id: Optional[int] = None
    create_new_case: bool = False
    case_title: Optional[str] = None
    confirmed_wallets: List[Dict[str, Any]] = Field(default_factory=list)
    fraud_category: Optional[str] = None
    estimated_loss_display: Optional[str] = None


class WalletValidateRequest(BaseModel):
    address: str
    network: Optional[str] = None


class WalletAnalyzeRequest(BaseModel):
    address: str
    network: str
    case_id: Optional[int] = None
    role_hint: Optional[str] = None
    prefer_live: bool = True
    limit: int = Field(default=30, ge=1, le=50)


class TraceRequest(BaseModel):
    address: str
    network: str
    direction: str = "outgoing"
    algorithm: str = "bfs"
    max_depth: int = Field(default=4, ge=1, le=6)
    max_nodes: int = Field(default=60, ge=5, le=120)
    asset: Optional[str] = None
    min_amount: Optional[float] = None


class LiveCrawlRequest(BaseModel):
    address: str
    network: str
    case_id: Optional[int] = None
    direction: str = "outgoing"
    max_depth: int = Field(default=2, ge=1, le=3)
    max_wallets: int = Field(default=8, ge=1, le=15)
    tx_limit_per_wallet: int = Field(default=20, ge=5, le=40)
    prefer_live: bool = True


class VASPAttributeRequest(BaseModel):
    wallet_id: Optional[int] = None
    address: Optional[str] = None
    network: Optional[str] = None
    case_id: Optional[int] = None
    max_hops: int = Field(default=4, ge=0, le=6)


class VASPLabelCreateRequest(BaseModel):
    vasp_name: str
    category: str = "Exchange"
    wallet_address: str
    network: str
    address_type: str = "deposit_wallet"
    source: str
    source_reference: Optional[str] = None
    verification_status: str = "PROBABLE"
    confidence_basis: str = ""
    notes: str = ""


class VASPLabelUpdateRequest(BaseModel):
    verification_status: Optional[str] = None
    confidence_basis: Optional[str] = None
    notes: Optional[str] = None
    source_reference: Optional[str] = None


class CorrelationReviewRequest(BaseModel):
    verification_status: str  # CONFIRMED | DISMISSED | PENDING_REVIEW


class AIQueryRequest(BaseModel):
    question: str = Field(..., min_length=2, max_length=2000)
    case_id: Optional[int] = None
    mode: str = "qa"
    include_prompt_preview: bool = True


class SahyogDraftRequest(BaseModel):
    case_id: int
    intermediary_name: str = Field(..., min_length=2, max_length=200)
    notice_summary: str = Field(..., min_length=10, max_length=3000)
    content_urls: List[str] = Field(default_factory=list)


class ReportGenerateRequest(BaseModel):
    case_id: int
    title: Optional[str] = None
