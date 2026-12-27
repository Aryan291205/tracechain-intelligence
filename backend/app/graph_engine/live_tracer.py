"""Automated Recursive Multi-Hop Live Blockchain Crawler (PS 26182 & PS 26183).

Crawls real mainnet transfers hop-by-hop (BFS) across Ethereum, Polygon, TRON, and Bitcoin:
  - Respects rate limits with polite async pacing & strict max_depth / max_wallets caps
  - Auto-STOPS expansion at known VASP hot/deposit wallets, bridges, DEXs, mixers, and token contracts
    (avoids blowing API quotas on exchange wallets with millions of unrelated txs!)
  - Automatically flags Priority Freeze-Review Candidates (VASPs + freezable USDT/USDC exposure)
  - Automatically registers UNRESOLVED cross-chain bridge interactions for analyst follow-up
  - Automatically runs cross-complaint correlation discovery across all cases
"""
import asyncio
from collections import deque
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set

from sqlalchemy.orm import Session

from app.attribution.engine import attribute_wallet_to_vasps
from app.blockchain.base_adapter import FetchStatus
from app.blockchain.registry import (
    get_adapter_registry,
    persist_normalized_transactions,
    recalculate_wallet_profile,
)
from app.graph_engine.engine import trace_fund_flow
from app.intelligence.correlation import discover_cross_complaint_links
from app.ml.anomaly import score_wallet_anomaly
from app.models.entities import CrossChainCorrelation, Transaction, VASPAddressLabel, Wallet

TERMINAL_LABEL_TYPES = {"hot_wallet", "deposit_wallet", "cold_wallet", "bridge_contract", "dex_contract", "mixer_contract", "token_contract"}
FREEZABLE_STABLECOINS = {"USDT", "USDC"}


async def run_recursive_live_crawl(
    db: Session,
    *,
    start_address: str,
    network: str,
    case_id: Optional[int] = None,
    direction: str = "outgoing",
    max_depth: int = 2,
    max_wallets: int = 8,
    tx_limit_per_wallet: int = 20,
    prefer_live: bool = True,
) -> Dict[str, Any]:
    net = network.strip().lower()
    registry = get_adapter_registry()
    adapter = registry.get(net)
    vres = adapter.validate_address(start_address)
    if not vres.valid:
        return {"ok": False, "error": f"Invalid {net} address: {vres.reason}"}

    # Load known infrastructure labels for auto-stop & bridge/mixer/freeze flagging
    label_map: Dict[str, VASPAddressLabel] = {
        lbl.canonical_address: lbl
        for lbl in db.query(VASPAddressLabel).filter(VASPAddressLabel.network == net).all()
    }

    queue = deque([(vres.address, vres.canonical_address, 0)])
    visited: Set[str] = {vres.canonical_address}
    crawled_wallets: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    stopped_endpoints: List[Dict[str, Any]] = []
    total_new_txs = 0
    stablecoin_hits: Set[str] = set()
    bridge_hits: List[Dict[str, Any]] = []

    while queue and len(crawled_wallets) < max_wallets:
        addr_disp, addr_canon, depth = queue.popleft()

        # Check if this counterparty is already a known terminal entity (VASP/Bridge/Mixer/DEX)
        known_lbl = label_map.get(addr_canon)
        if depth > 0 and known_lbl and known_lbl.address_type in TERMINAL_LABEL_TYPES:
            stopped_endpoints.append({
                "address": addr_disp,
                "hop": depth,
                "entity": known_lbl.vasp.name if known_lbl.vasp else "Labeled Entity",
                "category": known_lbl.vasp.category if known_lbl.vasp else "Unknown",
                "address_type": known_lbl.address_type,
                "verification_status": known_lbl.verification_status,
                "data_provenance": known_lbl.data_provenance,
                "lawful_disclosure_contact": known_lbl.vasp.lawful_disclosure_contact if known_lbl.vasp else None,
            })
            continue

        # Ensure wallet record exists
        wallet = db.query(Wallet).filter(Wallet.network == net, Wallet.canonical_address == addr_canon).first()
        if not wallet:
            wallet = Wallet(
                address=addr_disp,
                canonical_address=addr_canon,
                network=net,
                case_id=case_id,
                role_hint="suspect" if depth == 0 else "intermediary",
                data_provenance="LIVE_BLOCKCHAIN" if prefer_live else "DEMO_DATA",
            )
            db.add(wallet)
            db.flush()

        fetch_status = "LOCAL_ONLY"
        inserted = 0
        provider = wallet.provider or "local_db"
        txs_for_expansion: List[Transaction] = []

        if prefer_live:
            resp = await adapter.fetch_address_activity(addr_disp, limit=tx_limit_per_wallet)
            fetch_status = resp.status.value
            provider = resp.provider
            if resp.status == FetchStatus.OK and resp.transactions:
                inserted = persist_normalized_transactions(db, resp.transactions, case_id=case_id or wallet.case_id)
                total_new_txs += inserted
                wallet.data_provenance = "LIVE_BLOCKCHAIN"
                wallet.provider = resp.provider
                wallet.coverage_status = "PARTIAL" if resp.is_partial else "OK"
            elif resp.status not in (FetchStatus.NO_TRANSACTIONS_FOUND,):
                errors.append({"address": addr_disp, "status": fetch_status, "error": resp.error_message})
                wallet.coverage_status = fetch_status
            # Polite throttling to respect free public API tiers (Etherscan 5/s, TronGrid anon)
            await asyncio.sleep(0.28)

        wallet.last_analyzed_at = datetime.now(timezone.utc)
        recalculate_wallet_profile(db, wallet)
        crawled_wallets.append({
            "address": wallet.address,
            "hop": depth,
            "status": fetch_status,
            "provider": provider,
            "new_txs": inserted,
            "incoming_tx_count": wallet.incoming_tx_count,
            "outgoing_tx_count": wallet.outgoing_tx_count,
        })

        # Inspect stored transactions connected to this wallet for next hops + bridges + stablecoins
        txs_for_expansion = db.query(Transaction).filter(
            Transaction.network == net,
            (Transaction.from_address == addr_canon) | (Transaction.to_address == addr_canon),
        ).order_by(Transaction.amount.desc()).limit(tx_limit_per_wallet).all()

        next_candidates: List[tuple] = []
        for tx in txs_for_expansion:
            if (tx.asset_symbol or "").upper() in FREEZABLE_STABLECOINS:
                stablecoin_hits.add(tx.asset_symbol.upper())

            # Detect real bridge/mixer/DEX interactions
            peer = tx.to_address if tx.from_address == addr_canon else tx.from_address
            peer_lbl = label_map.get(peer)
            if peer_lbl and peer_lbl.address_type in ("bridge_contract", "mixer_contract"):
                bridge_hits.append({
                    "tx_hash": tx.transaction_hash,
                    "source_address": tx.from_address,
                    "contract": peer,
                    "protocol": peer_lbl.vasp.name if peer_lbl.vasp else peer_lbl.associated_service,
                    "type": peer_lbl.address_type,
                    "amount": tx.amount,
                    "asset": tx.asset_symbol,
                    "timestamp": tx.timestamp.isoformat() if tx.timestamp else None,
                })
                if peer_lbl.address_type == "bridge_contract":
                    _upsert_unresolved_bridge(db, case_id, net, tx, peer_lbl)

            if depth >= max_depth:
                continue

            if direction in ("outgoing", "both") and tx.from_address == addr_canon and tx.to_address not in visited:
                next_candidates.append((tx.amount, tx.to_address))
            if direction in ("incoming", "both") and tx.to_address == addr_canon and tx.from_address not in visited:
                next_candidates.append((tx.amount, tx.from_address))

        # Prioritize highest-value transfers first!
        next_candidates.sort(key=lambda x: float(x[0] or 0), reverse=True)
        for _, cand in next_candidates[:4]:
            if cand not in visited:
                visited.add(cand)
                queue.append((cand, cand, depth + 1))

    # Run attribution & ML on start wallet + discover cross-complaint linkages
    start_wallet = db.query(Wallet).filter(Wallet.network == net, Wallet.canonical_address == vres.canonical_address).first()
    attribution = attribute_wallet_to_vasps(db, start_wallet, case_id=case_id, max_hops=max_depth + 1, persist=True)
    ml_result = score_wallet_anomaly(db, start_wallet, case_id=case_id, persist=True)
    cross_links = discover_cross_complaint_links(db, focus_case_id=case_id) if case_id else []
    db.commit()

    # Build Cytoscape graph over crawled network
    graph = trace_fund_flow(db, vres.address, net, direction=direction, algorithm="bfs", max_depth=max_depth + 1, max_nodes=80)

    # Assemble actionable Priority Freeze-Review Candidates (officer approval always required!)
    freeze_candidates = []
    for ep in stopped_endpoints:
        if ep["address_type"] in ("hot_wallet", "deposit_wallet", "cold_wallet"):
            freeze_candidates.append({
                "priority": "HIGH" if ep["address_type"] == "deposit_wallet" else "MEDIUM",
                "target_type": "VASP / Centralized Exchange",
                "entity": ep["entity"],
                "address": ep["address"],
                "network": net,
                "hop_distance": ep["hop"],
                "verification_status": ep["verification_status"],
                "lawful_disclosure_contact": ep["lawful_disclosure_contact"],
                "recommended_action": "Prepare officer-approved lawful disclosure & freeze request referencing supporting tx hashes.",
            })
    if stablecoin_hits:
        freeze_candidates.append({
            "priority": "HIGH",
            "target_type": "Stablecoin Issuer (Admin Freeze Capable)",
            "entity": ", ".join(sorted(stablecoin_hits)) + " Issuer (Tether / Circle)",
            "address": vres.address,
            "network": net,
            "hop_distance": 0,
            "verification_status": "VERIFIED",
            "lawful_disclosure_contact": "https://tether.to/en/law-enforcement/ | https://www.circle.com/en/legal/law-enforcement",
            "recommended_action": "Freezable stablecoin movement observed. Authorized LEA may request issuer review for suspect holdings.",
        })

    return {
        "ok": True,
        "start_address": vres.address,
        "network": net,
        "crawl_summary": {
            "wallets_crawled": len(crawled_wallets),
            "total_new_live_txs": total_new_txs,
            "max_depth": max_depth,
            "max_wallets": max_wallets,
            "stopped_at_known_entities": len(stopped_endpoints),
            "bridge_or_mixer_hits": len(bridge_hits),
            "cross_complaint_links_found": len(cross_links),
            "errors": errors,
        },
        "crawled_wallets": crawled_wallets,
        "stopped_endpoints": stopped_endpoints,
        "bridge_and_mixer_hits": bridge_hits,
        "freeze_review_candidates": freeze_candidates,
        "attribution": attribution,
        "ml_assessment": ml_result,
        "graph": graph,
        "legal_notice": (
            "Unhosted wallets cannot be technically frozen. Freeze/disclosure actions apply only to centralized VASPs "
            "or freezable stablecoin issuers and MUST be approved and issued by an authorized officer."
        ),
    }


def _upsert_unresolved_bridge(db: Session, case_id: Optional[int], net: str, tx: Transaction, lbl: VASPAddressLabel):
    exists = db.query(CrossChainCorrelation).filter(
        CrossChainCorrelation.source_network == net,
        CrossChainCorrelation.source_tx_hash == tx.transaction_hash,
    ).first()
    if exists:
        return
    db.add(CrossChainCorrelation(
        case_id=case_id,
        bridge_protocol=lbl.vasp.name if lbl.vasp else "Documented Bridge Contract",
        source_network=net,
        source_tx_hash=tx.transaction_hash,
        source_address=tx.from_address,
        source_asset=tx.asset_symbol,
        source_amount=tx.amount,
        source_timestamp=tx.timestamp,
        destination_network="pending_verification",
        correlation_status="UNRESOLVED",
        signals=[
            f"Live on-chain interaction with verified bridge contract {lbl.wallet_address} ({lbl.associated_service}).",
        ],
        limitations=[
            "Destination-chain settlement requires protocol-specific relayer/message-ID lookup (not inferred from amount alone).",
        ],
        data_provenance=tx.data_provenance,
    ))
    db.flush()
