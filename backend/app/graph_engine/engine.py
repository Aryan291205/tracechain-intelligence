from collections import deque
from datetime import timezone
from typing import Any, Dict, List, Optional, Set, Tuple

import networkx as nx
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import CrossChainCorrelation, Transaction, VASPAddressLabel, Wallet


def _norm_addr(network: str, addr: str) -> str:
    if network in ("ethereum", "sepolia", "bsc", "polygon"):
        return (addr or "").lower()
    return addr or ""


def _node_key(network: str, addr: str) -> str:
    return f"{network}:{_norm_addr(network, addr)}"


def build_networkx_graph(
    db: Session,
    network: Optional[str] = None,
    case_id: Optional[int] = None,
    asset: Optional[str] = None,
    min_amount: Optional[float] = None,
) -> Tuple[nx.MultiDiGraph, Dict[str, Any]]:
    """Constructs a directed multi-graph from normalized transactions and VASP labels."""
    q = db.query(Transaction)
    if network:
        q = q.filter(Transaction.network == network.lower())
    if case_id is not None:
        q = q.filter(Transaction.case_id == case_id)
    if asset:
        q = q.filter(Transaction.asset_symbol == asset.upper())
    if min_amount is not None:
        q = q.filter(Transaction.amount >= min_amount)
    txs = q.order_by(Transaction.timestamp.asc()).all()

    labels_q = db.query(VASPAddressLabel)
    if network:
        labels_q = labels_q.filter(VASPAddressLabel.network == network.lower())
    label_map: Dict[str, VASPAddressLabel] = {
        _node_key(lbl.network, lbl.canonical_address): lbl for lbl in labels_q.all()
    }

    wallet_map: Dict[str, Wallet] = {}
    wq = db.query(Wallet)
    if network:
        wq = wq.filter(Wallet.network == network.lower())
    for w in wq.all():
        wallet_map[_node_key(w.network, w.canonical_address)] = w

    G = nx.MultiDiGraph()

    def ensure_node(net: str, addr: str):
        nk = _node_key(net, addr)
        if nk in G:
            return nk
        lbl = label_map.get(nk)
        wal = wallet_map.get(nk)
        category = "unknown"
        display_label = f"{addr[:6]}...{addr[-4:]}" if len(addr) > 12 else addr
        vasp_name = None
        verification_status = "UNKNOWN"
        provenance = "UNVERIFIED_INFERENCE"

        if lbl:
            vasp_name = lbl.vasp.name if lbl.vasp else "Labeled Entity"
            category = "bridge" if "bridge" in (lbl.address_type or "").lower() else "vasp"
            display_label = f"{vasp_name} ({lbl.address_type.replace('_', ' ')})"
            verification_status = lbl.verification_status
            provenance = lbl.data_provenance
        elif wal:
            if wal.role_hint == "victim":
                category = "victim"
            elif wal.role_hint == "suspect":
                category = "suspect"
            elif wal.role_hint == "intermediary":
                category = "intermediary"
            provenance = wal.data_provenance

        G.add_node(
            nk,
            address=_norm_addr(net, addr),
            network=net,
            category=category,
            label=display_label,
            vasp_name=vasp_name,
            verification_status=verification_status,
            provenance=provenance,
            case_id=wal.case_id if wal else None,
        )
        return nk

    for tx in txs:
        src = ensure_node(tx.network, tx.from_address)
        dst = ensure_node(tx.network, tx.to_address)
        ts_iso = None
        if tx.timestamp:
            dt = tx.timestamp if tx.timestamp.tzinfo else tx.timestamp.replace(tzinfo=timezone.utc)
            ts_iso = dt.isoformat()
        G.add_edge(
            src,
            dst,
            key=f"{tx.network}:{tx.transaction_hash}:{tx.log_index}",
            transaction_hash=tx.transaction_hash,
            network=tx.network,
            asset=tx.asset_symbol,
            amount=float(tx.amount),
            timestamp=ts_iso,
            block_number=tx.block_number,
            tx_type=tx.transaction_type,
            provider=tx.provider,
            provenance=tx.data_provenance,
            case_id=tx.case_id,
            cost=1.0,  # explicit hop cost for Dijkstra
        )

    # Include cross-chain bridge correlations as special dashed edges when not filtering single network
    if not network:
        cc_q = db.query(CrossChainCorrelation)
        if case_id is not None:
            cc_q = cc_q.filter(CrossChainCorrelation.case_id == case_id)
        for cc in cc_q.all():
            if cc.destination_address and cc.destination_network:
                src = ensure_node(cc.source_network, cc.source_address)
                dst = ensure_node(cc.destination_network, cc.destination_address)
                G.add_edge(
                    src,
                    dst,
                    key=f"bridge:{cc.id}",
                    transaction_hash=cc.source_tx_hash,
                    network=f"{cc.source_network}->{cc.destination_network}",
                    asset=f"{cc.source_asset}->{cc.destination_asset or cc.source_asset}",
                    amount=float(cc.source_amount),
                    timestamp=cc.source_timestamp.isoformat() if cc.source_timestamp else None,
                    tx_type="cross_chain_bridge",
                    provider=cc.bridge_protocol,
                    provenance=cc.data_provenance,
                    correlation_status=cc.correlation_status,
                    cost=1.5,
                )

    return G, {"label_map": label_map, "tx_count": len(txs)}


def trace_fund_flow(
    db: Session,
    start_address: str,
    network: str,
    direction: str = "outgoing",
    algorithm: str = "bfs",
    max_depth: int = 4,
    max_nodes: int = 80,
    asset: Optional[str] = None,
    min_amount: Optional[float] = None,
) -> Dict[str, Any]:
    """Performs BFS or DFS multi-hop tracing returning Cytoscape elements and analytical metrics."""
    G, _meta = build_networkx_graph(db, asset=asset, min_amount=min_amount)
    start_key = _node_key(network.lower(), start_address)
    if start_key not in G:
        return {
            "found": False,
            "start_node": start_key,
            "elements": {"nodes": [], "edges": []},
            "metrics": {"nodes": 0, "edges": 0, "vasp_endpoints": 0, "communities": 0},
            "paths_to_vasp": [],
            "temporal_patterns": [],
            "limitations": [
                "Start wallet has no indexed transactions in the TRACECHAIN database yet. Run Wallet Analysis first."
            ],
        }

    visited_depth: Dict[str, int] = {start_key: 0}
    if algorithm == "dfs":
        stack: List[Tuple[str, int]] = [(start_key, 0)]
        while stack and len(visited_depth) < max_nodes:
            curr, depth = stack.pop()
            if depth >= max_depth:
                continue
            neighbors = _get_neighbors(G, curr, direction)
            for nb in neighbors:
                if nb not in visited_depth:
                    visited_depth[nb] = depth + 1
                    stack.append((nb, depth + 1))
    else:
        q = deque([(start_key, 0)])
        while q and len(visited_depth) < max_nodes:
            curr, depth = q.popleft()
            if depth >= max_depth:
                continue
            neighbors = _get_neighbors(G, curr, direction)
            for nb in neighbors:
                if nb not in visited_depth:
                    visited_depth[nb] = depth + 1
                    q.append((nb, depth + 1))

    sub: nx.MultiDiGraph = G.subgraph(visited_depth.keys()).copy()
    simple_di = nx.DiGraph()
    for u, v, data in sub.edges(data=True):
        simple_di.add_edge(u, v, cost=data.get("cost", 1.0), amount=data.get("amount", 0.0))

    # PageRank & communities
    try:
        pagerank = nx.pagerank(simple_di) if len(simple_di) > 1 else {start_key: 1.0}
    except Exception:
        pagerank = {n: 1.0 / max(len(simple_di), 1) for n in simple_di.nodes()}

    undirected = simple_di.to_undirected()
    components = list(nx.connected_components(undirected)) if len(undirected) > 0 else []
    try:
        communities = list(nx.community.louvain_communities(undirected, seed=42)) if len(undirected) >= 2 else [set(undirected.nodes())]
    except Exception:
        communities = components
    comm_map = {}
    for cid, cnodes in enumerate(communities):
        for n in cnodes:
            comm_map[n] = cid

    # Find shortest paths to known VASPs (Dijkstra with explicit hop cost)
    vasp_nodes = [n for n, d in sub.nodes(data=True) if d.get("category") in ("vasp", "bridge")]
    paths_to_vasp = []
    for vn in vasp_nodes:
        try:
            path = nx.dijkstra_path(simple_di, start_key, vn, weight="cost")
            paths_to_vasp.append({
                "vasp_node": vn,
                "vasp_name": sub.nodes[vn].get("vasp_name"),
                "verification_status": sub.nodes[vn].get("verification_status"),
                "hop_count": len(path) - 1,
                "path": path,
                "note": "Shortest hop path does not prove single-entity ownership; inspect individual transaction timestamps and amounts.",
            })
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            continue

    # Detect temporal layering / rapid splitting patterns
    temporal_patterns = _detect_temporal_patterns(sub)

    nodes_out = []
    for nk, data in sub.nodes(data=True):
        nodes_out.append({
            "data": {
                "id": nk,
                "address": data["address"],
                "network": data["network"],
                "label": data["label"],
                "category": "origin" if nk == start_key else data["category"],
                "vasp_name": data.get("vasp_name"),
                "verification_status": data.get("verification_status"),
                "provenance": data.get("provenance"),
                "hop_distance": visited_depth.get(nk, 0),
                "pagerank": round(pagerank.get(nk, 0.0), 4),
                "community_id": comm_map.get(nk, 0),
                "case_id": data.get("case_id"),
            }
        })

    edges_out = []
    for u, v, k, data in sub.edges(keys=True, data=True):
        edges_out.append({
            "data": {
                "id": k,
                "source": u,
                "target": v,
                "transaction_hash": data.get("transaction_hash"),
                "network": data.get("network"),
                "asset": data.get("asset"),
                "amount": data.get("amount"),
                "label": f"{data.get('amount', 0):,.4g} {data.get('asset', '')}",
                "timestamp": data.get("timestamp"),
                "block_number": data.get("block_number"),
                "tx_type": data.get("tx_type"),
                "provider": data.get("provider"),
                "provenance": data.get("provenance"),
                "correlation_status": data.get("correlation_status"),
            }
        })

    return {
        "found": True,
        "start_node": start_key,
        "algorithm": algorithm,
        "direction": direction,
        "max_depth": max_depth,
        "elements": {"nodes": nodes_out, "edges": edges_out},
        "metrics": {
            "nodes": len(nodes_out),
            "edges": len(edges_out),
            "vasp_endpoints": len(vasp_nodes),
            "connected_components": len(components),
            "communities": len(communities),
            "capped_at_max_nodes": len(visited_depth) >= max_nodes,
        },
        "paths_to_vasp": paths_to_vasp,
        "temporal_patterns": temporal_patterns,
        "limitations": [
            "Graph connectivity does NOT establish common real-world ownership.",
            "Shared exchange hot wallets can connect unrelated customers.",
            "Shortest path uses uniform hop cost and must be verified against timestamp ordering.",
        ],
    }


def _get_neighbors(G: nx.MultiDiGraph, node: str, direction: str) -> List[str]:
    if direction == "outgoing":
        return list(G.successors(node))
    if direction == "incoming":
        return list(G.predecessors(node))
    return list(set(G.successors(node)) | set(G.predecessors(node)))


def _detect_temporal_patterns(G: nx.MultiDiGraph) -> List[Dict[str, Any]]:
    patterns = []
    for n in G.nodes():
        out_edges = list(G.out_edges(n, data=True))
        in_edges = list(G.in_edges(n, data=True))
        if len(out_edges) >= 3:
            unique_dsts = {v for _, v, _ in out_edges}
            if len(unique_dsts) >= 3:
                patterns.append({
                    "pattern": "fan_out_splitting_typology",
                    "node": n,
                    "detail": f"Wallet transferred funds to {len(unique_dsts)} distinct destinations ({len(out_edges)} outgoing edges).",
                    "interpretation": "Possible fund-splitting typology — requires analyst verification, not proof of laundering.",
                })
        if len(in_edges) >= 3:
            unique_srcs = {u for u, _, _ in in_edges}
            if len(unique_srcs) >= 3:
                patterns.append({
                    "pattern": "consolidation_hub_typology",
                    "node": n,
                    "detail": f"Wallet received funds from {len(unique_srcs)} distinct senders ({len(in_edges)} incoming edges).",
                    "interpretation": "Possible consolidation/collection wallet or service deposit hub.",
                })
    return patterns


def neo4j_status() -> Dict[str, Any]:
    settings = get_settings()
    if not settings.NEO4J_ENABLED:
        return {
            "enabled": False,
            "engine": "networkx_in_process",
            "message": "Using real NetworkX graph engine locally. Enable NEO4J_ENABLED=true with Docker Compose for persistent Neo4j GDS storage.",
        }
    try:
        import neo4j  # type: ignore
        driver = neo4j.GraphDatabase.driver(settings.NEO4J_URI, auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD))
        driver.verify_connectivity()
        driver.close()
        return {"enabled": True, "engine": "neo4j+networkx", "uri": settings.NEO4J_URI, "status": "CONNECTED"}
    except Exception as exc:
        return {"enabled": True, "engine": "networkx_fallback", "status": "UNAVAILABLE", "error": str(exc)}
