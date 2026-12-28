import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.blockchain.base_adapter import (
    AdapterResponse,
    BaseBlockchainAdapter,
    FetchStatus,
    NormalizedTransaction,
    ValidationResult,
)
from app.blockchain.ethereum.validator import validate_evm_address, validate_evm_tx_hash
from app.core.config import get_settings

ERC20_TRANSFER_TOPIC = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"


class EthereumAdapter(BaseBlockchainAdapter):
    network = "ethereum"
    chain_id = "1"
    adapter_version = "1.0.0"

    def __init__(self, rpc_url: Optional[str] = None, network_name: str = "ethereum", chain_id: str = "1"):
        self.settings = get_settings()
        self.network = network_name
        self.chain_id = chain_id
        self.rpc_url = rpc_url or self.settings.ETHEREUM_RPC_URL
        self.timeout = self.settings.BLOCKCHAIN_HTTP_TIMEOUT
        self.max_retries = self.settings.BLOCKCHAIN_MAX_RETRIES

    def validate_address(self, address: str) -> ValidationResult:
        return validate_evm_address(address, network=self.network)

    def status_info(self) -> Dict[str, Any]:
        return {
            "network": self.network,
            "chain_id": self.chain_id,
            "model": "account_evm",
            "phase": "Phase 1" if self.network == "ethereum" else "Phase 2",
            "live_apis_enabled": self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS,
            "indexed_history_provider": "etherscan_v2" if self.settings.ETHERSCAN_API_KEY else ("blockscout_v2" if self.network == "ethereum" else "json_rpc_only"),
            "rpc_configured": bool(self.rpc_url),
            "api_key_configured": bool(self.settings.ETHERSCAN_API_KEY),
            "limitations": [
                "Standard JSON-RPC does not index full address history without Etherscan/Blockscout/Alchemy.",
                "Internal contract-call ETH transfers may require trace APIs.",
            ],
        }

    async def _http_get_json(self, url: str, params: Optional[Dict[str, Any]] = None) -> tuple[int, Any, str]:
        last_err = ""
        for attempt in range(self.max_retries + 1):
            try:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    resp = await client.get(url, params=params, headers={"User-Agent": "TRACECHAIN-Intelligence/1.0"})
                    if resp.status_code == 429:
                        last_err = "Rate limited by upstream blockchain API (HTTP 429)."
                        await asyncio.sleep(0.8 * (2 ** attempt))
                        continue
                    if resp.status_code >= 500:
                        last_err = f"Upstream provider error (HTTP {resp.status_code})."
                        await asyncio.sleep(0.6 * (2 ** attempt))
                        continue
                    return resp.status_code, resp.json(), ""
            except Exception as exc:
                last_err = str(exc)
                await asyncio.sleep(0.5 * (attempt + 1))
        return 0, None, last_err

    async def _rpc_call(self, method: str, params: List[Any]) -> tuple[Optional[Any], str]:
        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                resp = await client.post(
                    self.rpc_url,
                    json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
                )
                if resp.status_code != 200:
                    return None, f"RPC HTTP {resp.status_code}"
                body = resp.json()
                if "error" in body:
                    return None, str(body["error"].get("message", body["error"]))
                return body.get("result"), ""
        except Exception as exc:
            return None, str(exc)

    async def fetch_address_activity(self, address: str, limit: int = 50) -> AdapterResponse:
        val = self.validate_address(address)
        if not val.valid:
            return AdapterResponse(
                status=FetchStatus.INVALID_ADDRESS,
                network=self.network,
                address=address,
                provider="validator",
                error_message=val.reason,
            )
        if not self.settings.ENABLE_LIVE_BLOCKCHAIN_APIS:
            return AdapterResponse(
                status=FetchStatus.NOT_CONFIGURED,
                network=self.network,
                address=val.address,
                provider="disabled",
                error_message="Live blockchain APIs are disabled in configuration (ENABLE_LIVE_BLOCKCHAIN_APIS=false).",
            )

        # 1) Etherscan V2 if key is provided (supports Ethereum mainnet, Sepolia testnet + EVM chains)
        if self.settings.ETHERSCAN_API_KEY and self.network in ("ethereum", "sepolia", "bsc", "polygon"):
            res = await self._fetch_via_etherscan(val.address, limit)
            if res.status in (FetchStatus.OK, FetchStatus.NO_TRANSACTIONS_FOUND):
                return res
            if self.network in ("ethereum", "sepolia"):
                return res

        # 2) Blockscout V2 free public API (Ethereum mainnet / Sepolia — no key required!)
        if self.network in ("ethereum", "sepolia"):
            res = await self._fetch_via_blockscout(val.address, limit)
            if res.status in (FetchStatus.OK, FetchStatus.NO_TRANSACTIONS_FOUND):
                return res

        # 3) Fallback JSON-RPC balance/nonce check (honestly reports history limitation)
        bal_hex, bal_err = await self._rpc_call("eth_getBalance", [val.address, "latest"])
        nonce_hex, _ = await self._rpc_call("eth_getTransactionCount", [val.address, "latest"])
        if bal_hex is not None:
            eth_bal = int(bal_hex, 16) / 1e18
            nonce = int(nonce_hex, 16) if nonce_hex else 0
            return AdapterResponse(
                status=FetchStatus.HISTORICAL_DATA_UNAVAILABLE,
                network=self.network,
                address=val.address,
                provider=f"json_rpc:{self.rpc_url}",
                error_message="Live RPC reachable, but full address history requires an indexed provider (Etherscan V2 / Blockscout).",
                metadata={"live_balance_native": round(eth_bal, 6), "tx_nonce": nonce},
                limitations=["Configure ETHERSCAN_API_KEY or an indexed RPC provider for complete historical transfer lists."],
            )

        return AdapterResponse(
            status=FetchStatus.PROVIDER_UNAVAILABLE,
            network=self.network,
            address=val.address,
            provider=self.network,
            error_message=bal_err or "Unable to reach upstream Ethereum providers.",
            limitations=["Check internet connectivity or configure ETHERSCAN_API_KEY / ETHEREUM_RPC_URL."],
        )

    async def _fetch_via_blockscout(self, address: str, limit: int) -> AdapterResponse:
        base = ("https://eth-sepolia.blockscout.com/api/v2" if self.network == "sepolia" else self.settings.BLOCKSCOUT_ETH_API).rstrip("/")
        txs: List[NormalizedTransaction] = []
        is_partial = False

        # Native transactions
        code, body, err = await self._http_get_json(f"{base}/addresses/{address}/transactions")
        if code == 429:
            return AdapterResponse(status=FetchStatus.RATE_LIMITED, network=self.network, address=address, provider="blockscout_v2", error_message=err)
        if code != 200 or not isinstance(body, dict):
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network=self.network, address=address, provider="blockscout_v2", error_message=err or f"HTTP {code}")

        items = body.get("items", []) or []
        if len(items) > limit:
            is_partial = True
        for item in items[:limit]:
            try:
                val_wei = int(item.get("value") or "0")
                fee_info = item.get("fee") or {}
                fee_eth = int(fee_info.get("value") or "0") / 1e18 if fee_info.get("value") else None
                ts = None
                if item.get("timestamp"):
                    ts = datetime.fromisoformat(str(item["timestamp"]).replace("Z", "+00:00"))
                from_addr = (item.get("from") or {}).get("hash") or ""
                to_addr = (item.get("to") or {}).get("hash") or ""
                if not from_addr or not to_addr:
                    continue
                txs.append(NormalizedTransaction(
                    chain_id=self.chain_id,
                    network=self.network,
                    transaction_hash=str(item.get("hash", "")),
                    log_index=0,
                    block_number=item.get("block_number") or item.get("block"),
                    timestamp=ts,
                    from_address=from_addr.lower(),
                    to_address=to_addr.lower(),
                    asset_symbol="ETH",
                    asset_contract=None,
                    amount=round(val_wei / 1e18, 8),
                    amount_raw=str(val_wei),
                    fee=fee_eth,
                    transaction_type="contract_call" if (item.get("tx_types") and "contract_call" in item.get("tx_types")) else "native_transfer",
                    transaction_status="confirmed" if item.get("result") == "success" else str(item.get("result") or "unknown"),
                    provider="blockscout_v2",
                    adapter_version=self.adapter_version,
                    data_provenance="LIVE_BLOCKCHAIN",
                    raw_data={"hash": item.get("hash"), "method": item.get("method"), "tx_types": item.get("tx_types")},
                ))
            except Exception:
                continue

        # ERC-20 token transfers
        tcode, tbody, _ = await self._http_get_json(f"{base}/addresses/{address}/token-transfers", params={"type": "ERC-20"})
        if tcode == 200 and isinstance(tbody, dict):
            t_items = tbody.get("items", []) or []
            if len(t_items) > limit:
                is_partial = True
            for idx, item in enumerate(t_items[:limit], start=1):
                try:
                    token = item.get("token") or {}
                    total = item.get("total") or {}
                    decimals = int(total.get("decimals") or token.get("decimals") or 18)
                    raw_val = str(total.get("value") or "0")
                    amt = int(raw_val) / (10 ** decimals) if raw_val.isdigit() else 0.0
                    ts = datetime.fromisoformat(str(item["timestamp"]).replace("Z", "+00:00")) if item.get("timestamp") else None
                    from_addr = (item.get("from") or {}).get("hash") or ""
                    to_addr = (item.get("to") or {}).get("hash") or ""
                    if not from_addr or not to_addr:
                        continue
                    txs.append(NormalizedTransaction(
                        chain_id=self.chain_id,
                        network=self.network,
                        transaction_hash=str(item.get("transaction_hash") or item.get("tx_hash") or ""),
                        log_index=idx,
                        block_number=item.get("block_number"),
                        timestamp=ts,
                        from_address=from_addr.lower(),
                        to_address=to_addr.lower(),
                        asset_symbol=str(token.get("symbol") or "ERC20"),
                        asset_contract=str(token.get("address") or "").lower() or None,
                        amount=round(amt, 8),
                        amount_raw=raw_val,
                        transaction_type="erc20_transfer",
                        transaction_status="confirmed",
                        provider="blockscout_v2",
                        adapter_version=self.adapter_version,
                        data_provenance="LIVE_BLOCKCHAIN",
                        raw_data={"token_name": token.get("name"), "method": item.get("method")},
                    ))
                except Exception:
                    continue

        if body.get("next_page_params"):
            is_partial = True

        status = FetchStatus.OK if txs else FetchStatus.NO_TRANSACTIONS_FOUND
        return AdapterResponse(
            status=status,
            network=self.network,
            address=address,
            provider="blockscout_v2",
            data_provenance="LIVE_BLOCKCHAIN",
            transactions=txs,
            is_partial=is_partial,
            limitations=[
                "Results capped to latest page (limit applied); set ETHERSCAN_API_KEY for extended pagination."
            ] if is_partial else [],
        )

    async def _fetch_via_etherscan(self, address: str, limit: int) -> AdapterResponse:
        base = self.settings.ETHERSCAN_API_BASE
        txs: List[NormalizedTransaction] = []
        common = {"chainid": self.chain_id, "address": address, "page": 1, "offset": limit, "sort": "desc", "apikey": self.settings.ETHERSCAN_API_KEY}

        code, body, err = await self._http_get_json(base, params={"module": "account", "action": "txlist", **common})
        if code != 200 or not isinstance(body, dict):
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE, network=self.network, address=address, provider="etherscan_v2", error_message=err or f"HTTP {code}")

        rows = body.get("result") if isinstance(body.get("result"), list) else []
        if body.get("status") == "0" and not rows:
            msg = str(body.get("message") or "")
            detail = str(body.get("result") or "")
            if "no transactions found" not in detail.lower() and "no transactions found" not in msg.lower():
                return AdapterResponse(
                    status=FetchStatus.PROVIDER_UNAVAILABLE,
                    network=self.network,
                    address=address,
                    provider="etherscan_v2",
                    error_message=detail or msg or "Etherscan V2 returned an error.",
                )
        for item in rows:
            try:
                val_wei = int(item.get("value") or "0")
                fee = (int(item.get("gasUsed") or 0) * int(item.get("gasPrice") or 0)) / 1e18
                ts = datetime.fromtimestamp(int(item["timeStamp"]), tz=timezone.utc) if item.get("timeStamp") else None
                txs.append(NormalizedTransaction(
                    chain_id=self.chain_id,
                    network=self.network,
                    transaction_hash=str(item.get("hash", "")),
                    log_index=0,
                    block_number=int(item["blockNumber"]) if item.get("blockNumber") else None,
                    timestamp=ts,
                    from_address=str(item.get("from", "")).lower(),
                    to_address=str(item.get("to", "")).lower(),
                    asset_symbol="ETH" if self.network in ("ethereum", "sepolia") else ("BNB" if self.network == "bsc" else "POL"),
                    amount=round(val_wei / 1e18, 8),
                    amount_raw=str(val_wei),
                    fee=round(fee, 8),
                    transaction_type="contract_call" if item.get("input", "0x") != "0x" else "native_transfer",
                    transaction_status="confirmed" if item.get("isError") == "0" else "failed",
                    provider="etherscan_v2",
                    adapter_version=self.adapter_version,
                    data_provenance="LIVE_BLOCKCHAIN",
                    raw_data={"functionName": item.get("functionName", ""), "nonce": item.get("nonce")},
                ))
            except Exception:
                continue

        tcode, tbody, _ = await self._http_get_json(base, params={"module": "account", "action": "tokentx", **common})
        if tcode == 200 and isinstance(tbody, dict) and isinstance(tbody.get("result"), list):
            for idx, item in enumerate(tbody["result"], start=1):
                try:
                    decimals = int(item.get("tokenDecimal") or 18)
                    raw_val = str(item.get("value") or "0")
                    ts = datetime.fromtimestamp(int(item["timeStamp"]), tz=timezone.utc) if item.get("timeStamp") else None
                    txs.append(NormalizedTransaction(
                        chain_id=self.chain_id,
                        network=self.network,
                        transaction_hash=str(item.get("hash", "")),
                        log_index=idx,
                        block_number=int(item["blockNumber"]) if item.get("blockNumber") else None,
                        timestamp=ts,
                        from_address=str(item.get("from", "")).lower(),
                        to_address=str(item.get("to", "")).lower(),
                        asset_symbol=str(item.get("tokenSymbol") or "ERC20"),
                        asset_contract=str(item.get("contractAddress") or "").lower() or None,
                        amount=round(int(raw_val) / (10 ** decimals), 8),
                        amount_raw=raw_val,
                        transaction_type="erc20_transfer",
                        transaction_status="confirmed",
                        provider="etherscan_v2",
                        adapter_version=self.adapter_version,
                        data_provenance="LIVE_BLOCKCHAIN",
                        raw_data={"tokenName": item.get("tokenName", "")},
                    ))
                except Exception:
                    continue

        return AdapterResponse(
            status=FetchStatus.OK if txs else FetchStatus.NO_TRANSACTIONS_FOUND,
            network=self.network,
            address=address,
            provider="etherscan_v2",
            data_provenance="LIVE_BLOCKCHAIN",
            transactions=txs,
            is_partial=len(rows) >= limit,
        )

    async def fetch_transaction(self, tx_hash: str) -> AdapterResponse:
        if not validate_evm_tx_hash(tx_hash):
            return AdapterResponse(status=FetchStatus.INVALID_ADDRESS, network=self.network, address=tx_hash, provider="validator", error_message="Invalid EVM transaction hash format.")
        tx, err = await self._rpc_call("eth_getTransactionByHash", [tx_hash])
        if not tx:
            return AdapterResponse(status=FetchStatus.PROVIDER_UNAVAILABLE if err else FetchStatus.NO_TRANSACTIONS_FOUND, network=self.network, address=tx_hash, provider="json_rpc", error_message=err)
        receipt, _ = await self._rpc_call("eth_getTransactionReceipt", [tx_hash])
        val_wei = int(tx.get("value", "0x0"), 16)
        txs = [NormalizedTransaction(
            chain_id=self.chain_id,
            network=self.network,
            transaction_hash=tx_hash,
            block_number=int(tx["blockNumber"], 16) if tx.get("blockNumber") else None,
            from_address=(tx.get("from") or "").lower(),
            to_address=(tx.get("to") or "").lower(),
            asset_symbol="ETH" if self.network in ("ethereum", "sepolia") else ("BNB" if self.network == "bsc" else "POL"),
            amount=round(val_wei / 1e18, 8),
            amount_raw=str(val_wei),
            transaction_status="confirmed" if (receipt and receipt.get("status") == "0x1") else "pending",
            provider="json_rpc",
            raw_data={"nonce": tx.get("nonce"), "gas": tx.get("gas")},
        )]
        # Parse ERC-20 Transfer logs from receipt
        if receipt and isinstance(receipt.get("logs"), list):
            for idx, log in enumerate(receipt["logs"], start=1):
                topics = log.get("topics") or []
                if len(topics) >= 3 and topics[0].lower() == ERC20_TRANSFER_TOPIC:
                    from_a = "0x" + topics[1][-40:].lower()
                    to_a = "0x" + topics[2][-40:].lower()
                    raw_amt = int(log.get("data", "0x0"), 16)
                    txs.append(NormalizedTransaction(
                        chain_id=self.chain_id,
                        network=self.network,
                        transaction_hash=tx_hash,
                        log_index=idx,
                        block_number=int(log["blockNumber"], 16) if log.get("blockNumber") else None,
                        from_address=from_a,
                        to_address=to_a,
                        asset_symbol="ERC20",
                        asset_contract=(log.get("address") or "").lower(),
                        amount=float(raw_amt),
                        amount_raw=str(raw_amt),
                        transaction_type="erc20_transfer",
                        provider="json_rpc",
                        raw_data={"note": "Raw unscaled token units; token decimals lookup recommended."},
                    ))
        return AdapterResponse(status=FetchStatus.OK, network=self.network, address=tx_hash, provider="json_rpc", transactions=txs)
