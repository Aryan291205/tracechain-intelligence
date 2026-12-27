from collections import deque
from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session

from app.graph_engine.engine import build_networkx_graph, _node_key
from app.models.entities import AttributionFinding, VASPAddressLabel, Wallet

STANDARD_LIMITATIONS = [
    "Identifying a VASP-controlled wallet does NOT reveal the real-world customer identity.",
    "Exchange deposit/hot wallet attribution does NOT imply the exchange committed fraud.",
    "Customer KYC/account ownership requires lawful disclosure through official agency channels.",
]


def attribute_wallet_to_vasps(
    db: Session,
    wallet: Wallet,
    case_id: Optional[int] = None,
    max_hops: int = 4,
    persist: bool = True,
) -> Dict[str, Any]:
    """Determines direct and multi-hop VASP relationships strictly from documented labels."""
    G, meta = build_networkx_graph(db)
    label_map: Dict[str, VASPAddressLabel] = meta["label_map"]
    start_key = _node_key(wallet.network, wallet.canonical_address)

    findings_out: List[Dict[str, Any]] = []

    # Direct check
    if start_key in label_map:
        lbl = label_map[start_key]
        finding = _build_finding_dict(wallet, lbl, hop_distance=0, tx_hash=None)
        findings_out.append(finding)
        if persist:
            _upsert_finding(db, wallet, lbl, case_id or wallet.case_id, 0, None, finding)

    # Multi-hop BFS (including cross-chain bridge edges)
    if start_key in G:
        visited = {start_key: 0}
        parent_edge: Dict[str, Dict[str, Any]] = {}
        q = deque([(start_key, 0)])
        while q:
            curr, depth = q.popleft()
            if depth >= max_hops:
                continue
            for _, nxt, edata in G.out_edges(curr, data=True):
                if nxt not in visited:
                    visited[nxt] = depth + 1
                    parent_edge[nxt] = edata
                    q.append((nxt, depth + 1))

        for nk, hop in visited.items():
            if hop == 0:
                continue
            lbl = label_map.get(nk)
            if lbl:
                tx_hash = (parent_edge.get(nk) or {}).get("transaction_hash")
                finding = _build_finding_dict(wallet, lbl, hop_distance=hop, tx_hash=tx_hash)
                findings_out.append(finding)
                if persist:
                    _upsert_finding(db, wallet, lbl, case_id or wallet.case_id, hop, tx_hash, finding)

    if persist:
        db.flush()

    if not findings_out:
        return {
            "wallet_address": wallet.address,
            "network": wallet.network,
            "overall_status": "UNKNOWN",
            "findings": [],
            "explanation": (
                f"No direct or {max_hops}-hop interaction with a documented VASP label was found in indexed data."
            ),
            "limitations": STANDARD_LIMITATIONS + [
                "Absence of a match does not prove no VASP was involved; coverage depends on indexed transactions and label DB."
            ],
        }

    # Rank by fewest hops and strongest evidence tier
    rank_order = {"VERIFIED": 0, "STRONGLY_SUPPORTED": 1, "PROBABLE": 2, "UNKNOWN": 3}
    findings_out.sort(key=lambda f: (f["hop_distance"], rank_order.get(f["attribution_status"], 9)))

    return {
        "wallet_address": wallet.address,
        "network": wallet.network,
        "overall_status": findings_out[0]["attribution_status"],
        "nearest_vasp": findings_out[0]["vasp_name"],
        "findings": findings_out,
        "limitations": STANDARD_LIMITATIONS,
    }


def _downgrade_for_hops(base_status: str, hop_distance: int) -> str:
    """Indirect multi-hop exposure is weaker evidence than direct match."""
    if hop_distance <= 1:
        return base_status
    if base_status == "VERIFIED":
        return "STRONGLY_SUPPORTED"
    if base_status == "STRONGLY_SUPPORTED":
        return "PROBABLE"
    return base_status


def _build_finding_dict(wallet: Wallet, lbl: VASPAddressLabel, hop_distance: int, tx_hash: Optional[str]) -> Dict[str, Any]:
    effective_status = _downgrade_for_hops(lbl.verification_status, hop_distance)
    vasp_name = lbl.vasp.name if lbl.vasp else "Unknown Entity"
    relation = "Direct address match" if hop_distance == 0 else f"Reached via {hop_distance} outgoing hop(s)"
    evidence = [
        f"Matched labeled address: {lbl.wallet_address} ({lbl.network})",
        f"Address type: {lbl.address_type.replace('_', ' ')}",
        f"Label source: {lbl.source}",
        f"Source reference: {lbl.source_reference or 'Internal registry record'}",
        f"Base label status: {lbl.verification_status} | Last verified: {lbl.last_verified_at.isoformat() if lbl.last_verified_at else 'N/A'}",
    ]
    if tx_hash:
        evidence.append(f"Supporting transaction hash: {tx_hash}")
    if lbl.confidence_basis:
        evidence.append(f"Basis: {lbl.confidence_basis}")

    return {
        "vasp_id": lbl.vasp_id,
        "vasp_name": vasp_name,
        "vasp_category": lbl.vasp.category if lbl.vasp else "Unknown",
        "matched_address": lbl.wallet_address,
        "matched_network": lbl.network,
        "address_type": lbl.address_type,
        "hop_distance": hop_distance,
        "transaction_hash": tx_hash,
        "attribution_status": effective_status,
        "base_label_status": lbl.verification_status,
        "data_provenance": lbl.data_provenance,
        "explanation": (
            f"{relation} to {vasp_name} ({lbl.address_type.replace('_', ' ')}) on {lbl.network.upper()}. "
            f"Effective attribution status: {effective_status.replace('_', ' ')}."
        ),
        "supporting_evidence": evidence,
        "limitations": STANDARD_LIMITATIONS,
        "lawful_disclosure_contact": lbl.vasp.lawful_disclosure_contact if lbl.vasp else None,
    }


def _upsert_finding(db: Session, wallet: Wallet, lbl: VASPAddressLabel, case_id: Optional[int], hop: int, tx_hash: Optional[str], data: Dict[str, Any]):
    existing = (
        db.query(AttributionFinding)
        .filter(
            AttributionFinding.wallet_id == wallet.id,
            AttributionFinding.label_id == lbl.id,
            AttributionFinding.case_id == case_id,
        )
        .first()
    )
    if existing:
        existing.hop_distance = hop
        existing.transaction_hash = tx_hash
        existing.attribution_status = data["attribution_status"]
        existing.explanation = data["explanation"]
        existing.supporting_evidence = data["supporting_evidence"]
        existing.limitations = data["limitations"]
        return existing

    f = AttributionFinding(
        case_id=case_id,
        wallet_id=wallet.id,
        vasp_id=lbl.vasp_id,
        label_id=lbl.id,
        transaction_hash=tx_hash,
        hop_distance=hop,
        attribution_status=data["attribution_status"],
        explanation=data["explanation"],
        supporting_evidence=data["supporting_evidence"],
        limitations=data["limitations"],
        data_provenance=lbl.data_provenance,
    )
    db.add(f)
    return f
