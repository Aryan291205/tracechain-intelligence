import re
from datetime import datetime, timezone
from typing import Any, Dict, List

import base58
import httpx

from app.blockchain.base_adapter import (
    AdapterResponse,
    BaseBlockchainAdapter,
    FetchStatus,
    NormalizedTransaction,
    ValidationResult,
)
from app.core.config import get_settings

SOL_ADDR_RE = re.compile(r"^[1-9A-HJ-NP-Za-km-z]{32,44}$")


class SolanaAdapter(BaseBlockchainAdapter):
    network = "solana"
    chain_id = "solana-mainnet"
    adapter_version = "1.0.0-rpc"

    def __init__(self):
        self.settings = get_settings()
        self.rpc_url = self.settings.SOLANA_RPC_URL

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
            "phase": "Phase 3 (Read-Only RPC Active)",
            "live_apis_enabled": self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS,
            "indexed_history_provider": "solana_json_rpc",
            "api_key_configured": False,
            "limitations": [
                "Public mainnet RPC enforces rate limits; full SPL token inner-instruction decoding requires Helius/Shyft indexer.",
            ],
        }

    async def fetch_address_activity(self, address: str, limit: int = 10) -> AdapterResponse:
        val = self.validate_address(address)
        if not val.valid:
            return AdapterResponse(status=FetchStatus.INVALID_ADDRESS, network="solana", address=address, provider="validator", error_message=val.reason)
        if not self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS:
            return AdapterResponse(status=FetchStatus.NOT_CONFIGURED, network="solana", address=val.address, provider="disabled")

        try:
            async with httpx.AsyncClient(timeout=self.settings.BLOCKCHAIN_HTTP_TIMEOUT) as client:
                bal_resp = await client.post(
                    self.rpc_url,
                    json={"jsonrpc": "2.0", "id": 1, "method": "getBalance", "params": [val.address]},
                )
                sig_resp = await client.post(
                    self.rpc_url,
                    json={"jsonrpc": "2.0", "id": 2, "method": "getSignaturesForAddress", "params": [val.address, {"limit": min(limit, 15)}]},
                )
                if sig_resp.status_code == 429:
                    return AdapterResponse(status=FetchStatus.RATE_LIMITED, network="solana", address=val.address, provider="solana_json_rpc", error_message="Public Solana RPC rate limit reached.")
                if sig_resp.status_code != 200:
                    return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network="solana", address=val.address, provider="solana_json_rpc", error_message=f"HTTP {sig_resp.status_code}")

                bal_lamports = ((bal_resp.json().get("result") or {}).get("value")) if bal_resp.status_code == 200 else None
                sigs = sig_resp.json().get("result") or []
        except Exception as exc:
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network="solana", address=val.address, provider="solana_json_rpc", error_message=str(exc))

        txs: List[NormalizedTransaction] = []
        for s in sigs:
            ts = datetime.fromtimestamp(s["blockTime"], tz=timezone.utc) if s.get("blockTime") else None
            txs.append(NormalizedTransaction(
                chain_id=self.chain_id,
                network="solana",
                transaction_hash=str(s.get("signature", "")),
                block_number=s.get("slot"),
                timestamp=ts,
                from_address=val.address,
                to_address="solana_instruction_program",
                asset_symbol="SOL",
                amount=0.0,
                transaction_type="solana_signature_ref",
                transaction_status="failed" if s.get("err") else "confirmed",
                provider="solana_json_rpc",
                adapter_version=self.adapter_version,
                data_provenance="LIVE_BLOCKCHAIN",
                raw_data={"memo": s.get("memo"), "confirmationStatus": s.get("confirmationStatus")},
            ))

        return AdapterResponse(
            status=FetchStatus.OK if txs else FetchStatus.NO_TRANSACTIONS_FOUND,
            network="solana",
            address=val.address,
            provider="solana_json_rpc",
            data_provenance="LIVE_BLOCKCHAIN",
            transactions=txs,
            is_partial=len(sigs) >= min(limit, 15),
            metadata={"live_balance_sol": round(bal_lamports / 1e9, 6) if bal_lamports is not None else None},
            limitations=["Signature metadata fetched live; SPL inner-instruction transfer amounts require an indexed Solana API (e.g., Helius)."],
        )

    async def fetch_transaction(self, tx_hash: str) -> AdapterResponse:
        return AdapterResponse(status=FetchStatus.NOT_CONFIGURED, network="solana", address=tx_hash, provider="solana_json_rpc")
