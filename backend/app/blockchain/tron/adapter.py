import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List

import httpx

from app.blockchain.base_adapter import (
    AdapterResponse,
    BaseBlockchainAdapter,
    FetchStatus,
    NormalizedTransaction,
    ValidationResult,
)
from app.blockchain.tron.validator import tron_hex_to_base58, validate_tron_address, validate_tron_tx_hash
from app.core.config import get_settings


class TronAdapter(BaseBlockchainAdapter):
    network = "tron"
    chain_id = "tron-mainnet"
    adapter_version = "1.0.0"

    def __init__(self):
        self.settings = get_settings()
        self.base_url = self.settings.TRONGRID_API_BASE.rstrip("/")
        self.timeout = self.settings.BLOCKCHAIN_HTTP_TIMEOUT
        self.max_retries = self.settings.BLOCKCHAIN_MAX_RETRIES

    def validate_address(self, address: str) -> ValidationResult:
        return validate_tron_address(address)

    def status_info(self) -> Dict[str, Any]:
        return {
            "network": self.network,
            "chain_id": self.chain_id,
            "model": "account_tvm",
            "phase": "Phase 1",
            "live_apis_enabled": self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS,
            "indexed_history_provider": "trongrid_v1",
            "api_key_configured": bool(self.settings.TRONGRID_API_KEY),
            "limitations": [
                "Anonymous TronGrid tier enforces strict rate limits; configure TRONGRID_API_KEY for sustained tracing.",
                "Internal smart-contract TRX transfers may require additional event queries.",
            ],
        }

    def _headers(self) -> Dict[str, str]:
        h = {"Accept": "application/json", "User-Agent": "TRACECHAIN-Intelligence/1.0"}
        if self.settings.TRONGRID_API_KEY:
            h["TRON-PRO-API-KEY"] = self.settings.TRONGRID_API_KEY
        return h

    async def _get(self, path: str, params: Dict[str, Any]) -> tuple[int, Any, str]:
        last_err = ""
        url = f"{self.base_url}{path}"
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.get(url, params=params, headers=self._headers())
                    if resp.status_code == 429:
                        last_err = "TronGrid rate limit exceeded (HTTP 429)."
                        await asyncio.sleep(0.8 * (2 ** attempt))
                        continue
                    if resp.status_code >= 500:
                        last_err = f"TronGrid server error (HTTP {resp.status_code})."
                        await asyncio.sleep(0.6 * (2 ** attempt))
                        continue
                    return resp.status_code, resp.json(), ""
            except Exception as exc:
                last_err = str(exc)
                await asyncio.sleep(0.5 * (attempt + 1))
        return 0, None, last_err

    async def fetch_address_activity(self, address: str, limit: int = 50) -> AdapterResponse:
        val = self.validate_address(address)
        if not val.valid:
            return AdapterResponse(status=FetchStatus.INVALID_ADDRESS, network=self.network, address=address, provider="validator", error_message=val.reason)
        if not self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS:
            return AdapterResponse(status=FetchStatus.NOT_CONFIGURED, network=self.network, address=val.address, provider="disabled", error_message="Live blockchain APIs are disabled.")

        txs: List[NormalizedTransaction] = []
        is_partial = False

        # TRC-20 transfers (includes USDT TRC-20)
        code, body, err = await self._get(f"/v1/accounts/{val.address}/transactions/trc20", {"limit": min(limit, 50)})
        if code == 429:
            return AdapterResponse(status=FetchStatus.RATE_LIMITED, network=self.network, address=val.address, provider="trongrid", error_message=err)
        if code != 200 or not isinstance(body, dict):
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network=self.network, address=val.address, provider="trongrid", error_message=err or f"HTTP {code}")

        for idx, item in enumerate(body.get("data") or []):
            try:
                token = item.get("token_info") or {}
                decimals = int(token.get("decimals") or 6)
                raw_val = str(item.get("value") or "0")
                amt = int(raw_val) / (10 ** decimals) if raw_val.isdigit() else 0.0
                ts = datetime.fromtimestamp(item["block_timestamp"] / 1000.0, tz=timezone.utc) if item.get("block_timestamp") else None
                txs.append(NormalizedTransaction(
                    chain_id=self.chain_id,
                    network=self.network,
                    transaction_hash=str(item.get("transaction_id", "")),
                    log_index=idx + 1,
                    timestamp=ts,
                    from_address=str(item.get("from", "")),
                    to_address=str(item.get("to", "")),
                    asset_symbol=str(token.get("symbol") or "TRC20"),
                    asset_contract=str(token.get("address") or "") or None,
                    amount=round(amt, 8),
                    amount_raw=raw_val,
                    transaction_type="trc20_transfer",
                    transaction_status="confirmed",
                    provider="trongrid_v1",
                    adapter_version=self.adapter_version,
                    data_provenance="LIVE_BLOCKCHAIN",
                    raw_data={"type": item.get("type"), "token_name": token.get("name")},
                ))
            except Exception:
                continue
        if (body.get("meta") or {}).get("fingerprint"):
            is_partial = True

        # Native TRX transfers
        ncode, nbody, _ = await self._get(f"/v1/accounts/{val.address}/transactions", {"limit": min(limit, 30), "only_confirmed": "true"})
        if ncode == 200 and isinstance(nbody, dict):
            for item in nbody.get("data") or []:
                try:
                    contracts = ((item.get("raw_data") or {}).get("contract")) or []
                    if not contracts:
                        continue
                    c0 = contracts[0]
                    if c0.get("type") != "TransferContract":
                        continue
                    pv = (c0.get("parameter") or {}).get("value") or {}
                    owner_hex = pv.get("owner_address", "")
                    to_hex = pv.get("to_address", "")
                    if not owner_hex or not to_hex:
                        continue
                    raw_amt = int(pv.get("amount") or 0)
                    ts = datetime.fromtimestamp(item["block_timestamp"] / 1000.0, tz=timezone.utc) if item.get("block_timestamp") else None
                    txs.append(NormalizedTransaction(
                        chain_id=self.chain_id,
                        network=self.network,
                        transaction_hash=str(item.get("txID", "")),
                        log_index=0,
                        block_number=item.get("blockNumber"),
                        timestamp=ts,
                        from_address=tron_hex_to_base58(owner_hex) if owner_hex.startswith("41") else owner_hex,
                        to_address=tron_hex_to_base58(to_hex) if to_hex.startswith("41") else to_hex,
                        asset_symbol="TRX",
                        amount=round(raw_amt / 1e6, 6),
                        amount_raw=str(raw_amt),
                        transaction_type="native_transfer",
                        transaction_status="confirmed",
                        provider="trongrid_v1",
                        adapter_version=self.adapter_version,
                        data_provenance="LIVE_BLOCKCHAIN",
                        raw_data={"ret": item.get("ret")},
                    ))
                except Exception:
                    continue

        return AdapterResponse(
            status=FetchStatus.OK if txs else FetchStatus.NO_TRANSACTIONS_FOUND,
            network=self.network,
            address=val.address,
            provider="trongrid_v1",
            data_provenance="LIVE_BLOCKCHAIN",
            transactions=txs,
            is_partial=is_partial,
            limitations=["Pagination capped at first page; add TRONGRID_API_KEY for high-volume histories."] if is_partial else [],
        )

    async def fetch_transaction(self, tx_hash: str) -> AdapterResponse:
        if not validate_tron_tx_hash(tx_hash):
            return AdapterResponse(status=FetchStatus.INVALID_ADDRESS, network=self.network, address=tx_hash, provider="validator", error_message="Invalid TRON transaction hash (64 hex chars required).")
        code, body, err = await self._get(f"/v1/transactions/{tx_hash}/events", {})
        if code != 200 or not isinstance(body, dict):
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network=self.network, address=tx_hash, provider="trongrid_v1", error_message=err or f"HTTP {code}")
        return AdapterResponse(
            status=FetchStatus.OK if body.get("data") else FetchStatus.NO_TRANSACTIONS_FOUND,
            network=self.network,
            address=tx_hash,
            provider="trongrid_v1",
            metadata={"events": body.get("data", [])},
        )
