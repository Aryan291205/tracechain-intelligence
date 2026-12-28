from typing import Dict, List, Optional
from sqlalchemy.orm import Session

from app.blockchain.base_adapter import BaseBlockchainAdapter, NormalizedTransaction, ValidationResult
from app.blockchain.bitcoin_adapter import BitcoinAdapter
from app.blockchain.ethereum.adapter import EthereumAdapter
from app.blockchain.solana_adapter import SolanaAdapter
from app.blockchain.tron.adapter import TronAdapter
from app.core.config import get_settings
from app.models.entities import Transaction, Wallet


class AdapterRegistry:
    def __init__(self):
        settings = get_settings()
        self._adapters: Dict[str, BaseBlockchainAdapter] = {
            "ethereum": EthereumAdapter(rpc_url=settings.ETHEREUM_RPC_URL, network_name="ethereum", chain_id="1"),
            "sepolia": EthereumAdapter(rpc_url=settings.SEPOLIA_RPC_URL, network_name="sepolia", chain_id="11155111"),
            "tron": TronAdapter(),
            "bitcoin": BitcoinAdapter(),
            "bsc": EthereumAdapter(rpc_url=settings.BSC_RPC_URL, network_name="bsc", chain_id="56"),
            "polygon": EthereumAdapter(rpc_url=settings.POLYGON_RPC_URL, network_name="polygon", chain_id="137"),
            "solana": SolanaAdapter(),
        }

    def get(self, network: str) -> BaseBlockchainAdapter:
        key = (network or "").strip().lower()
        if key not in self._adapters:
            raise ValueError(f"Unsupported network '{network}'. Supported: {list(self._adapters.keys())}")
        return self._adapters[key]

    def list_statuses(self) -> List[dict]:
        return [adapter.status_info() for adapter in self._adapters.values()]

    def detect_and_validate(self, address: str, preferred_network: Optional[str] = None) -> ValidationResult:
        if preferred_network:
            return self.get(preferred_network).validate_address(address)
        for net in ("tron", "ethereum", "bitcoin", "solana"):
            res = self._adapters[net].validate_address(address)
            if res.valid:
                return res
        return ValidationResult(
            valid=False,
            network="unknown",
            address=(address or "").strip(),
            canonical_address=(address or "").strip(),
            reason="Address did not match Ethereum/EVM, TRON, Bitcoin, or Solana formats/checksums.",
        )


def persist_normalized_transactions(
    db: Session,
    txs: List[NormalizedTransaction],
    case_id: Optional[int] = None,
) -> int:
    """Idempotently stores normalized transactions (prevents duplicates via network+hash+log_index)."""
    inserted = 0
    for ntx in txs:
        exists = (
            db.query(Transaction.id)
            .filter(
                Transaction.network == ntx.network,
                Transaction.transaction_hash == ntx.transaction_hash,
                Transaction.log_index == ntx.log_index,
            )
            .first()
        )
        if exists:
            continue
        db.add(Transaction(
            transaction_hash=ntx.transaction_hash,
            log_index=ntx.log_index,
            network=ntx.network,
            chain_id=ntx.chain_id,
            block_number=ntx.block_number,
            timestamp=ntx.timestamp,
            from_address=ntx.from_address,
            to_address=ntx.to_address,
            asset_symbol=ntx.asset_symbol,
            asset_contract=ntx.asset_contract,
            amount=ntx.amount,
            amount_raw=ntx.amount_raw,
            fee=ntx.fee,
            transaction_type=ntx.transaction_type,
            transaction_status=ntx.transaction_status,
            provider=ntx.provider,
            adapter_version=ntx.adapter_version,
            data_provenance=ntx.data_provenance,
            raw_data=ntx.raw_data,
            case_id=case_id,
            retrieved_at=ntx.retrieved_at,
        ))
        inserted += 1
    db.flush()
    return inserted


def recalculate_wallet_profile(db: Session, wallet: Wallet) -> Wallet:
    """Computes observed incoming/outgoing stats from stored transactions (never claims current balance)."""
    addr_match = wallet.canonical_address
    txs = (
        db.query(Transaction)
        .filter(
            Transaction.network == wallet.network,
            (Transaction.from_address == addr_match) | (Transaction.to_address == addr_match),
        )
        .all()
    )
    inc_val = 0.0
    out_val = 0.0
    inc_cnt = 0
    out_cnt = 0
    counterparties = set()
    timestamps = []

    for tx in txs:
        if tx.timestamp:
            timestamps.append(tx.timestamp)
        if tx.to_address == addr_match:
            inc_val += float(tx.amount or 0.0)
            inc_cnt += 1
            counterparties.add(tx.from_address)
        if tx.from_address == addr_match:
            out_val += float(tx.amount or 0.0)
            out_cnt += 1
            counterparties.add(tx.to_address)

    counterparties.discard(addr_match)
    wallet.total_incoming = round(inc_val, 6)
    wallet.total_outgoing = round(out_val, 6)
    wallet.incoming_tx_count = inc_cnt
    wallet.outgoing_tx_count = out_cnt
    wallet.unique_counterparties = len(counterparties)
    if timestamps:
        wallet.first_observed_at = min(timestamps)
        wallet.last_observed_at = max(timestamps)
    db.flush()
    return wallet


_registry = None


def get_adapter_registry() -> AdapterRegistry:
    global _registry
    if _registry is None:
        _registry = AdapterRegistry()
    return _registry
