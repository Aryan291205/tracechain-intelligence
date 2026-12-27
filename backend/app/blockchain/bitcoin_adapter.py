import hashlib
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

BTC_BECH32_RE = re.compile(r"^bc1[ac-hj-np-z02-9]{25,87}$", re.IGNORECASE)
BTC_B58_RE = re.compile(r"^[13][1-9A-HJ-NP-Za-km-z]{25,34}$")


def validate_bitcoin_address(address: str) -> ValidationResult:
    cleaned = (address or "").strip()
    if BTC_BECH32_RE.match(cleaned):
        return ValidationResult(
            valid=True, network="bitcoin", address=cleaned.lower(), canonical_address=cleaned.lower(),
            format_type="bech32_segwit", checksum_valid=None,
            reason="Valid Bitcoin Bech32 SegWit address format.",
        )
    if BTC_B58_RE.match(cleaned):
        try:
            decoded = base58.b58decode(cleaned)
            if len(decoded) != 25:
                raise ValueError("Invalid decoded length.")
            payload, checksum = decoded[:21], decoded[21:]
            calc = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
            if checksum != calc:
                return ValidationResult(
                    valid=False, network="bitcoin", address=cleaned, canonical_address=cleaned,
                    format_type="base58check", checksum_valid=False,
                    reason="Bitcoin Base58Check checksum failed.",
                )
            return ValidationResult(
                valid=True, network="bitcoin", address=cleaned, canonical_address=cleaned,
                format_type="btc_p2pkh_p2sh", checksum_valid=True,
                reason="Valid Bitcoin Base58Check address.",
            )
        except Exception as exc:
            return ValidationResult(valid=False, network="bitcoin", address=cleaned, canonical_address=cleaned, reason=str(exc))

    return ValidationResult(
        valid=False, network="bitcoin", address=cleaned, canonical_address=cleaned,
        reason="Address must be valid Bitcoin Legacy (1...), P2SH (3...), or Bech32 (bc1...).",
    )


class BitcoinAdapter(BaseBlockchainAdapter):
    network = "bitcoin"
    chain_id = "btc-mainnet"
    adapter_version = "1.0.0"

    def __init__(self):
        self.settings = get_settings()
        self.base_url = self.settings.BITCOIN_API_BASE.rstrip("/")

    def validate_address(self, address: str) -> ValidationResult:
        return validate_bitcoin_address(address)

    def status_info(self) -> Dict[str, Any]:
        return {
            "network": self.network,
            "chain_id": self.chain_id,
            "model": "utxo",
            "phase": "Phase 2",
            "live_apis_enabled": self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS,
            "indexed_history_provider": "mempool_esplora_readonly",
            "api_key_configured": False,
            "limitations": [
                "UTXO transactions may have multiple inputs and outputs; do not treat input-to-output pairs as simple account transfers.",
                "Co-spend heuristics do not conclusively establish common wallet ownership.",
            ],
        }

    async def fetch_address_activity(self, address: str, limit: int = 25) -> AdapterResponse:
        val = self.validate_address(address)
        if not val.valid:
            return AdapterResponse(status=FetchStatus.INVALID_ADDRESS, network=self.network, address=address, provider="validator", error_message=val.reason)
        if not self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS:
            return AdapterResponse(status=FetchStatus.NOT_CONFIGURED, network=self.network, address=val.address, provider="disabled")

        try:
            async with httpx.AsyncClient(timeout=self.settings.BLOCKCHAIN_HTTP_TIMEOUT) as client:
                resp = await client.get(f"{self.base_url}/address/{val.address}/txs")
                if resp.status_code != 200:
                    return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network=self.network, address=val.address, provider="mempool_esplora", error_message=f"HTTP {resp.status_code}")
                rows = resp.json()
        except Exception as exc:
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network=self.network, address=val.address, provider="mempool_esplora", error_message=str(exc))

        txs: List[NormalizedTransaction] = []
        for tx in (rows or [])[:limit]:
            status_obj = tx.get("status") or {}
            ts = datetime.fromtimestamp(status_obj["block_time"], tz=timezone.utc) if status_obj.get("block_time") else None
            vin_addrs = [((vin.get("prevout") or {}).get("scriptpubkey_address") or "coinbase") for vin in (tx.get("vin") or [])]
            vouts = tx.get("vout") or []
            primary_in = vin_addrs[0] if vin_addrs else "unknown"
            for idx, vout in enumerate(vouts[:4]):
                out_addr = vout.get("scriptpubkey_address") or "op_return"
                sats = int(vout.get("value") or 0)
                txs.append(NormalizedTransaction(
                    chain_id=self.chain_id,
                    network=self.network,
                    transaction_hash=str(tx.get("txid", "")),
                    log_index=idx,
                    block_number=status_obj.get("block_height"),
                    timestamp=ts,
                    from_address=primary_in,
                    to_address=out_addr,
                    asset_symbol="BTC",
                    amount=round(sats / 1e8, 8),
                    amount_raw=str(sats),
                    fee=round(int(tx.get("fee") or 0) / 1e8, 8),
                    transaction_type="utxo_output",
                    transaction_status="confirmed" if status_obj.get("confirmed") else "unconfirmed",
                    provider="mempool_esplora",
                    adapter_version=self.adapter_version,
                    data_provenance="LIVE_BLOCKCHAIN",
                    raw_data={"vin_count": len(vin_addrs), "vout_count": len(vouts), "note": "UTXO semantics preserved"},
                ))

        return AdapterResponse(
            status=FetchStatus.OK if txs else FetchStatus.NO_TRANSACTIONS_FOUND,
            network=self.network,
            address=val.address,
            provider="mempool_esplora",
            transactions=txs,
            is_partial=len(rows or []) > limit,
            limitations=["UTXO model: multiple inputs/outputs simplified to primary input for visual graph edges; raw counts preserved."],
        )

    async def fetch_transaction(self, tx_hash: str) -> AdapterResponse:
        return AdapterResponse(status=FetchStatus.NOT_CONFIGURED, network=self.network, address=tx_hash, provider="mempool_esplora", error_message="Single UTXO tx endpoint deferred to Phase 2 expansion.")
