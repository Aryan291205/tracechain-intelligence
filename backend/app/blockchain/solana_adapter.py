import re
from typing import Any, Dict
import base58
from app.blockchain.base_adapter import AdapterResponse, BaseBlockchainAdapter, FetchStatus, ValidationResult

SOL_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


class SolanaAdapter(BaseBlockchainAdapter):
    network = "solana"
    chain_id = "solana-mainnet"
    adapter_version = "0.1.0-boundary"

    def validate_address(self, address: str) -> ValidationResult:
        cleaned = (address or "").strip()
        if not SOL_ADDR_RE.match(cleaned):
            return ValidationResult(valid=False, network="solana", address=cleaned, canonical_address=cleaned, reason="Invalid Base58 Solana public key format.")
        try:
            raw = base58.b58decode(cleaned)
            if len(raw) != 32:
                return ValidationResult(valid=False, network="solana", address=cleaned, canonical_address=cleaned, reason="Decoded Solana public key must be exactly 32 bytes.")
            return ValidationResult(valid=True, network="solana", address=cleaned, canonical_address=cleaned, format_type="solana_ed25519_pubkey", checksum_valid=None, reason="Valid 32-byte Base58 Solana public key.")
        except Exception as exc:
            return ValidationResult(valid=False, network="solana", address=cleaned, canonical_address=cleaned, reason=str(exc))

    def status_info(self) -> Dict[str, Any]:
        return {
            "network": self.network,
            "chain_id": self.chain_id,
            "model": "account_instruction_oriented",
            "phase": "Phase 3",
            "live_apis_enabled": False,
            "indexed_history_provider": "boundary_only",
            "api_key_configured": False,
            "limitations": [
                "Solana instruction-oriented parser is scheduled for Phase 3. Address validation is active; live tx parsing is not yet enabled.",
            ],
        }

    async def fetch_address_activity(self, address: str, limit: int = 50) -> AdapterResponse:
        val = self.validate_address(address)
        if not val.valid:
            return AdapterResponse(status=FetchStatus.INVALID_ADDRESS, network="solana", address=address, provider="validator", error_message=val.reason)
        return AdapterResponse(
            status=FetchStatus.NOT_CONFIGURED,
            network="solana",
            address=val.address,
            provider="solana_phase3_boundary",
            error_message="Solana SPL/instruction parsing is a Phase 3 module boundary.",
        )

    async def fetch_transaction(self, tx_hash: str) -> AdapterResponse:
        return AdapterResponse(status=FetchStatus.NOT_CONFIGURED, network="solana", address=tx_hash, provider="solana_phase3_boundary", error_message="Phase 3 boundary.")
