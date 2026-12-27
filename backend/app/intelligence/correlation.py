from collections import defaultdict
from typing import Any, Dict, List, Optional, Set
from sqlalchemy.orm import Session

from app.core.permissions import get_accessible_case_ids
from app.models.entities import CrossComplaintLink, InvestigationCase, Transaction, Wallet


def discover_cross_complaint_links(db: Session, focus_case_id: Optional[int] = None) -> List[CrossComplaintLink]:
    """Scans stored wallets & transactions to discover shared addresses/txs across cases."""
    tx_cases: Dict[tuple, Set[int]] = defaultdict(set)
    addr_cases: Dict[tuple, Set[int]] = defaultdict(set)
    addr_txs: Dict[tuple, List[str]] = defaultdict(list)

    for w in db.query(Wallet).filter(Wallet.case_id.isnot(None)).all():
        addr_cases[(w.network, w.canonical_address)].add(w.case_id)

    for tx in db.query(Transaction).filter(Transaction.case_id.isnot(None)).all():
        tx_cases[(tx.network, tx.transaction_hash)].add(tx.case_id)
        for addr in (tx.from_address, tx.to_address):
            key = (tx.network, addr)
            addr_cases[key].add(tx.case_id)
            if len(addr_txs[key]) < 5 and tx.transaction_hash not in addr_txs[key]:
                addr_txs[key].append(tx.transaction_hash)

    created_or_existing: List[CrossComplaintLink] = []

    def upsert_link(c1: int, c2: int, rel_type: str, shared_id: str, net: str, tx_list: List[str], explanation: str):
        src, dst = (c1, c2) if c1 < c2 else (c2, c1)
        if focus_case_id is not None and focus_case_id not in (src, dst):
            return
        existing = (
            db.query(CrossComplaintLink)
            .filter(
                CrossComplaintLink.source_case_id == src,
                CrossComplaintLink.target_case_id == dst,
                CrossComplaintLink.relationship_type == rel_type,
                CrossComplaintLink.shared_identifier == shared_id,
            )
            .first()
        )
        if existing:
            created_or_existing.append(existing)
            return
        link = CrossComplaintLink(
            source_case_id=src,
            target_case_id=dst,
            relationship_type=rel_type,
            shared_identifier=shared_id,
            network=net,
            supporting_tx_hashes=tx_list[:5],
            explanation=explanation,
            verification_status="PENDING_REVIEW",
            data_provenance="DEMO_DATA",
        )
        db.add(link)
        db.flush()
        created_or_existing.append(link)

    for (net, addr), cids in addr_cases.items():
        if len(cids) > 1:
            cid_list = sorted(cids)
            for i in range(len(cid_list)):
                for j in range(i + 1, len(cid_list)):
                    upsert_link(
                        cid_list[i],
                        cid_list[j],
                        "shared_wallet_or_intermediary",
                        addr,
                        net,
                        addr_txs.get((net, addr), []),
                        f"Address {addr} on {net.upper()} appears in transactions/wallets linked to both investigations. "
                        f"Connectivity requires analyst verification and does not confirm common ownership (may be a shared service).",
                    )

    for (net, tx_hash), cids in tx_cases.items():
        if len(cids) > 1:
            cid_list = sorted(cids)
            for i in range(len(cid_list)):
                for j in range(i + 1, len(cid_list)):
                    upsert_link(
                        cid_list[i],
                        cid_list[j],
                        "shared_transaction_hash",
                        tx_hash,
                        net,
                        [tx_hash],
                        f"Transaction {tx_hash} on {net.upper()} is referenced by both investigation cases.",
                    )

    db.commit()
    return created_or_existing


def serialize_links_for_user(db: Session, user, links: List[CrossComplaintLink]) -> List[Dict[str, Any]]:
    """Enforces ABAC confidentiality: never leaks restricted case titles/descriptions to unassigned users."""
    accessible = get_accessible_case_ids(db, user)
    case_map = {c.id: c for c in db.query(InvestigationCase).all()}
    out = []
    for lnk in links:
        src_case = case_map.get(lnk.source_case_id)
        dst_case = case_map.get(lnk.target_case_id)
        src_allowed = accessible is None or lnk.source_case_id in accessible
        dst_allowed = accessible is None or lnk.target_case_id in accessible
        out.append({
            "id": lnk.id,
            "source_case_id": lnk.source_case_id,
            "source_case_ref": src_case.case_reference if src_case else f"CASE-{lnk.source_case_id}",
            "source_case_title": src_case.title if (src_case and src_allowed) else "[RESTRICTED — Request Access]",
            "target_case_id": lnk.target_case_id,
            "target_case_ref": dst_case.case_reference if dst_case else f"CASE-{lnk.target_case_id}",
            "target_case_title": dst_case.title if (dst_case and dst_allowed) else "[RESTRICTED — Request Access]",
            "target_access_permitted": dst_allowed and src_allowed,
            "relationship_type": lnk.relationship_type,
            "shared_identifier": lnk.shared_identifier,
            "network": lnk.network,
            "supporting_tx_hashes": lnk.supporting_tx_hashes,
            "explanation": lnk.explanation,
            "verification_status": lnk.verification_status,
            "data_provenance": lnk.data_provenance,
            "created_at": lnk.created_at.isoformat() if lnk.created_at else None,
        })
    return out
