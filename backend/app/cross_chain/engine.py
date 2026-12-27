from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from app.models.entities import CrossChainCorrelation, Transaction

# Reference bridge contracts (publicly documented mainnet protocols; demo records marked clearly)
KNOWN_BRIDGES = [
    {
        "protocol": "Stargate / LayerZero",
        "network": "ethereum",
        "contract_prefix": "0x8731d54e",
        "supported_dest": ["bsc", "polygon", "arbitrum"],
        "mechanism": "omnichain_message_liquidity_pool",
    },
    {
        "protocol": "TRON-ETH Cross-Chain Bridge (Demo Ref)",
        "network": "ethereum",
        "contract_prefix": "0x40ec5b33",
        "supported_dest": ["tron", "polygon"],
        "mechanism": "lock_and_mint_relayer",
    },
]


def analyze_cross_chain_correlations(
    db: Session,
    case_id: Optional[int] = None,
    address: Optional[str] = None,
) -> Dict[str, Any]:
    """Returns protocol-grounded cross-chain correlations with strict uncertainty labeling."""
    q = db.query(CrossChainCorrelation)
    if case_id is not None:
        q = q.filter(CrossChainCorrelation.case_id == case_id)
    if address:
        norm = address.lower() if address.startswith("0x") else address
        q = q.filter(
            (CrossChainCorrelation.source_address == norm)
            | (CrossChainCorrelation.destination_address == norm)
        )
    records = q.order_by(CrossChainCorrelation.source_timestamp.desc()).all()

    items: List[Dict[str, Any]] = []
    for r in records:
        items.append({
            "id": r.id,
            "case_id": r.case_id,
            "bridge_protocol": r.bridge_protocol,
            "source_network": r.source_network,
            "source_tx_hash": r.source_tx_hash,
            "source_address": r.source_address,
            "source_asset": r.source_asset,
            "source_amount": r.source_amount,
            "source_timestamp": r.source_timestamp.isoformat() if r.source_timestamp else None,
            "destination_network": r.destination_network,
            "destination_tx_hash": r.destination_tx_hash,
            "destination_address": r.destination_address,
            "destination_asset": r.destination_asset,
            "destination_amount": r.destination_amount,
            "destination_timestamp": r.destination_timestamp.isoformat() if r.destination_timestamp else None,
            "protocol_message_id": r.protocol_message_id,
            "correlation_status": r.correlation_status,
            "signals": r.signals,
            "limitations": r.limitations,
            "data_provenance": r.data_provenance,
        })

    # Also detect any raw bridge interactions in transactions that are not yet correlated
    tx_q = db.query(Transaction).filter(Transaction.transaction_type.in_(["bridge_deposit", "contract_call"]))
    if case_id is not None:
        tx_q = tx_q.filter(Transaction.case_id == case_id)
    unresolved_count = 0
    existing_hashes = {r.source_tx_hash for r in records}
    for tx in tx_q.all():
        if tx.transaction_hash in existing_hashes:
            continue
        if any(tx.to_address.lower().startswith(b["contract_prefix"]) for b in KNOWN_BRIDGES):
            unresolved_count += 1

    return {
        "total_correlations": len(items),
        "confirmed": sum(1 for i in items if i["correlation_status"] == "CONFIRMED"),
        "probable": sum(1 for i in items if i["correlation_status"] == "PROBABLE"),
        "unresolved": sum(1 for i in items if i["correlation_status"] == "UNRESOLVED") + unresolved_count,
        "correlations": items,
        "methodology_note": (
            "Amount and timestamp similarity alone NEVER establish a confirmed bridge transfer. "
            "CONFIRMED status requires matching protocol message/nonce IDs or verifiable relayer event logs."
        ),
    }
