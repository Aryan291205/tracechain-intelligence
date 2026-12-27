from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional


class FetchStatus(str, Enum):
    OK = "OK"
    NO_TRANSACTIONS_FOUND = "NO_TRANSACTIONS_FOUND"
    PROVIDER_UNAVAILABLE = "PROVIDER_UNAVAILABLE"
    RATE_LIMITED = "RATE_LIMITED"
    HISTORICAL_DATA_UNAVAILABLE = "HISTORICAL_DATA_UNAVAILABLE"
    INVALID_ADDRESS = "INVALID_ADDRESS"
    NETWORK_MISMATCH = "NETWORK_MISMATCH"
    NOT_CONFIGURED = "NOT_CONFIGURED"


@dataclass
class ValidationResult:
    valid: bool
    network: str
    address: str
    canonical_address: str
    format_type: str = ""
    checksum_valid: Optional[bool] = None
    reason: str = ""


@dataclass
class NormalizedTransaction:
    chain_id: str
    network: str
    transaction_hash: str
    from_address: str
    to_address: str
    asset_symbol: str
    amount: float
    provider: str
    log_index: int = 0
    block_number: Optional[int] = None
    timestamp: Optional[datetime] = None
    asset_contract: Optional[str] = None
    amount_raw: Optional[str] = None
    fee: Optional[float] = None
    transaction_type: str = "native_transfer"
    transaction_status: str = "confirmed"
    adapter_version: str = "1.0.0"
    data_provenance: str = "LIVE_BLOCKCHAIN"
    raw_data: Optional[Dict[str, Any]] = None
    retrieved_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class AdapterResponse:
    status: FetchStatus
    network: str
    address: str
    provider: str
    data_provenance: str = "LIVE_BLOCKCHAIN"
    transactions: List[NormalizedTransaction] = field(default_factory=list)
    is_partial: bool = False
    error_message: str = ""
    limitations: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)


class BaseBlockchainAdapter(ABC):
    network: str
    chain_id: str
    adapter_version: str = "1.0.0"

    @abstractmethod
    def validate_address(self, address: str) -> ValidationResult:
        """Validates format and checksum strictly without guessing."""

    @abstractmethod
    async def fetch_address_activity(self, address: str, limit: int = 50) -> AdapterResponse:
        """Retrieves normalized incoming/outgoing transfers with honest coverage reporting."""

    @abstractmethod
    async def fetch_transaction(self, tx_hash: str) -> AdapterResponse:
        """Retrieves a single transaction by hash."""

    @abstractmethod
    def status_info(self) -> Dict[str, Any]:
        """Returns honest adapter capability and configuration status."""
