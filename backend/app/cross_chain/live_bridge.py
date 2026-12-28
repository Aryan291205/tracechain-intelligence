"""Live cross-chain bridge correlation via public, keyless protocol APIs.

Supported protocols:
  - LayerZero / Stargate (https://scan.layerzero-api.com/v1/messages/tx/{tx_hash})
  - Wormhole (https://api.wormholescan.io/api/v1/operations?txHash={tx_hash})

Strict forensic rule:
  CONFIRMED requires BOTH a verifiable protocol message ID (GUID / VAA ID)
  AND a destination-chain settlement transaction hash.
  In-flight messages without settlement are marked PROBABLE.
  Missing or unreachable lookups return UNRESOLVED honestly — never fabricated.
"""
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import CrossChainCorrelation

LZ_SCAN_BASE = "https://scan.layerzero-api.com/v1"
WORMHOLE_SCAN_BASE = "https://api.wormholescan.io/api/v1"

WORMHOLE_CHAIN_NAMES = {
    1: "solana",
    2: "ethereum",
    4: "bsc",
    5: "polygon",
    6: "avalanche",
    10: "fantom",
    22: "aptos",
    23: "arbitrum",
    24: "optimism",
    30: "base",
    21: "sui",
}


def _parse_ts(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            return datetime.fromtimestamp(float(value), tz=timezone.utc)
        except (ValueError, OSError):
            return None
    if isinstance(value, str):
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            return None
    return None


def parse_layerzero_message(msg: Dict[str, Any]) -> Dict[str, Any]:
    """Normalizes a single LayerZero Scan message record into our correlation schema."""
    pathway = msg.get("pathway") or {}
    sender = pathway.get("sender") or {}
    receiver = pathway.get("receiver") or {}
    src_tx = (msg.get("source") or {}).get("tx") or {}
    dst_tx = (msg.get("destination") or {}).get("tx") or {}
    status_name = str((msg.get("status") or {}).get("name") or "").upper()
    transfers = msg.get("transfers") or []

    src_hash = src_tx.get("txHash") or ""
    dst_hash = dst_tx.get("txHash")
    guid = msg.get("guid") or ""

    asset = "CROSS_CHAIN_MSG"
    amount = 0.0
    if transfers and isinstance(transfers, list) and isinstance(transfers[0], dict):
        t0 = transfers[0]
        asset = str(t0.get("symbol") or t0.get("tokenSymbol") or asset)
        try:
            amount = float(t0.get("amount") or 0.0)
        except (TypeError, ValueError):
            amount = 0.0

    src_chain = str(sender.get("chain") or f"lz-eid-{pathway.get('srcEid', 'unknown')}").lower()
    dst_chain = str(receiver.get("chain") or f"lz-eid-{pathway.get('dstEid', 'unknown')}").lower()
    app_name = sender.get("name") or receiver.get("name") or "LayerZero / Stargate"

    if status_name == "DELIVERED" and dst_hash and guid:
        corr_status = "CONFIRMED"
    elif guid and status_name in ("INFLIGHT", "CONFIRMING", "PENDING"):
        corr_status = "PROBABLE"
    else:
        corr_status = "UNRESOLVED"

    signals = [
        f"LayerZero protocol message GUID matched: {guid}" if guid else "No LayerZero GUID returned.",
        f"Pathway: {src_chain} (EID {pathway.get('srcEid')}) → {dst_chain} (EID {pathway.get('dstEid')}), nonce {pathway.get('nonce')}.",
        f"Protocol delivery status: {status_name or 'UNKNOWN'}.",
    ]
    if dst_hash:
        signals.append(f"Destination settlement tx confirmed: {dst_hash}.")

    limitations = [
        "Cross-chain message proves bridge delivery between contracts/accounts, not identical real-world ownership.",
    ]
    if amount == 0.0:
        limitations.append("Token transfer amount not decoded in message summary; inspect source/destination tx logs.")

    return {
        "bridge_protocol": f"LayerZero — {app_name}",
        "source_network": src_chain,
        "source_tx_hash": src_hash,
        "source_address": str(src_tx.get("from") or sender.get("address") or "").lower(),
        "source_asset": asset,
        "source_amount": amount,
        "source_timestamp": _parse_ts(src_tx.get("blockTimestamp") or msg.get("created")),
        "destination_network": dst_chain,
        "destination_tx_hash": dst_hash,
        "destination_address": str(receiver.get("address") or "").lower() or None,
        "destination_asset": asset,
        "destination_amount": amount if dst_hash else None,
        "destination_timestamp": _parse_ts(dst_tx.get("blockTimestamp") or msg.get("updated")),
        "protocol_message_id": guid or None,
        "correlation_status": corr_status,
        "signals": signals,
        "limitations": limitations,
        "data_provenance": "LIVE_BLOCKCHAIN",
        "provider": "layerzero_scan",
    }


def parse_wormhole_operation(op: Dict[str, Any]) -> Dict[str, Any]:
    """Normalizes a single Wormholescan operation record into our correlation schema."""
    op_id = str(op.get("id") or "")
    src = op.get("sourceChain") or {}
    dst = op.get("targetChain") or {}
    data = op.get("data") or {}
    src_tx = src.get("transaction") or {}
    dst_tx = dst.get("transaction") or {}

    src_chain_id = src.get("chainId") or op.get("emitterChain")
    dst_chain_id = dst.get("chainId")
    src_chain = WORMHOLE_CHAIN_NAMES.get(src_chain_id, f"wh-chain-{src_chain_id}")
    dst_chain = WORMHOLE_CHAIN_NAMES.get(dst_chain_id, f"wh-chain-{dst_chain_id}" if dst_chain_id else "pending")

    src_hash = src_tx.get("txHash") or ""
    dst_hash = dst_tx.get("txHash")

    asset = str(data.get("symbol") or "WH_MSG")
    try:
        amount = float(data.get("tokenAmount") or 0.0)
    except (TypeError, ValueError):
        amount = 0.0

    if op_id and dst_hash:
        corr_status = "CONFIRMED"
    elif op_id and src_hash:
        corr_status = "PROBABLE"
    else:
        corr_status = "UNRESOLVED"

    signals = [
        f"Wormhole VAA operation ID matched: {op_id}." if op_id else "No Wormhole operation ID returned.",
        f"Source chain: {src_chain} (Wormhole ID {src_chain_id}).",
    ]
    if dst_hash:
        signals.append(f"Destination redemption confirmed on {dst_chain}: {dst_hash}.")
    else:
        signals.append("Destination redemption tx not yet observed (VAA may be pending relay/redemption).")

    limitations = [
        "Wormhole VAA proves cross-chain message attestation; final recipient wallet ownership still requires attribution.",
    ]

    return {
        "bridge_protocol": "Wormhole",
        "source_network": src_chain,
        "source_tx_hash": src_hash,
        "source_address": str(src.get("from") or op.get("emitterAddress") or ""),
        "source_asset": asset,
        "source_amount": amount,
        "source_timestamp": _parse_ts(src.get("timestamp")),
        "destination_network": dst_chain,
        "destination_tx_hash": dst_hash,
        "destination_address": str(dst.get("to") or "") or None,
        "destination_asset": asset,
        "destination_amount": amount if dst_hash else None,
        "destination_timestamp": _parse_ts(dst.get("timestamp")),
        "protocol_message_id": op_id or None,
        "correlation_status": corr_status,
        "signals": signals,
        "limitations": limitations,
        "data_provenance": "LIVE_BLOCKCHAIN",
        "provider": "wormholescan",
    }


async def correlate_live_bridge_tx(tx_hash: str, timeout: Optional[int] = None) -> Dict[str, Any]:
    """Queries LayerZero Scan and Wormholescan for a real cross-chain bridge transaction hash."""
    cleaned = (tx_hash or "").strip()
    if len(cleaned) < 16:
        return {"found": False, "status": "INVALID_TX_HASH", "matches": [], "errors": ["Transaction hash is too short."]}

    settings = get_settings()
    req_timeout = timeout or settings.BLOCKCHAIN_HTTP_TIMEOUT
    matches: List[Dict[str, Any]] = []
    errors: List[str] = []

    async with httpx.AsyncClient(timeout=req_timeout) as client:
        # 1) LayerZero Scan (covers Stargate, OFTs, omnichain bridges)
        try:
            lz_resp = await client.get(f"{LZ_SCAN_BASE}/messages/tx/{cleaned}")
            if lz_resp.status_code == 200:
                for msg in (lz_resp.json().get("data") or []):
                    matches.append(parse_layerzero_message(msg))
            elif lz_resp.status_code not in (400, 404):
                errors.append(f"LayerZero Scan HTTP {lz_resp.status_code}")
        except Exception as exc:
            errors.append(f"LayerZero Scan unreachable: {exc}")

        # 2) Wormholescan (covers Wormhole Token Bridge / CCTP / Portal)
        try:
            wh_resp = await client.get(f"{WORMHOLE_SCAN_BASE}/operations", params={"txHash": cleaned})
            if wh_resp.status_code == 200:
                for op in (wh_resp.json().get("operations") or []):
                    matches.append(parse_wormhole_operation(op))
            elif wh_resp.status_code not in (400, 404):
                errors.append(f"Wormholescan HTTP {wh_resp.status_code}")
        except Exception as exc:
            errors.append(f"Wormholescan unreachable: {exc}")

    return {
        "found": len(matches) > 0,
        "status": "OK" if matches else ("PROVIDER_UNAVAILABLE" if errors else "NO_BRIDGE_MATCH_FOUND"),
        "tx_hash": cleaned,
        "matches": matches,
        "errors": errors,
        "providers_checked": ["layerzero_scan", "wormholescan"],
    }


def persist_bridge_correlations(
    db: Session,
    matches: List[Dict[str, Any]],
    case_id: Optional[int] = None,
) -> List[CrossChainCorrelation]:
    """Idempotently stores live bridge correlations keyed by source_tx_hash + protocol_message_id."""
    saved: List[CrossChainCorrelation] = []
    for m in matches:
        existing = (
            db.query(CrossChainCorrelation)
            .filter(
                CrossChainCorrelation.source_tx_hash == m["source_tx_hash"],
                CrossChainCorrelation.protocol_message_id == m["protocol_message_id"],
            )
            .first()
        )
        if existing:
            # Refresh settlement fields if an INFLIGHT message became DELIVERED
            if existing.correlation_status != "CONFIRMED" and m["correlation_status"] == "CONFIRMED":
                existing.destination_tx_hash = m["destination_tx_hash"]
                existing.destination_timestamp = m["destination_timestamp"]
                existing.correlation_status = "CONFIRMED"
                existing.signals = m["signals"]
            if case_id is not None and not existing.case_id:
                existing.case_id = case_id
            saved.append(existing)
            continue

        row = CrossChainCorrelation(
            case_id=case_id,
            bridge_protocol=m["bridge_protocol"],
            source_network=m["source_network"],
            source_tx_hash=m["source_tx_hash"],
            source_address=m["source_address"],
            source_asset=m["source_asset"],
            source_amount=m["source_amount"],
            source_timestamp=m["source_timestamp"],
            destination_network=m["destination_network"],
            destination_tx_hash=m["destination_tx_hash"],
            destination_address=m["destination_address"],
            destination_asset=m["destination_asset"],
            destination_amount=m["destination_amount"],
            destination_timestamp=m["destination_timestamp"],
            protocol_message_id=m["protocol_message_id"],
            correlation_status=m["correlation_status"],
            signals=m["signals"],
            limitations=m["limitations"],
            data_provenance=m["data_provenance"],
        )
        db.add(row)
        saved.append(row)
    db.flush()
    return saved
