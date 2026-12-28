"""Optional Neo4j graph synchronization layer.

Synchronizes normalized transactions, wallets, and VASP attribution labels from the
primary relational database into Neo4j using idempotent Cypher MERGE statements.
When NEO4J_ENABLED is false, returns an honest disabled status without failing.
"""
from typing import Any, Dict

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import Transaction, VASPAddressLabel


def sync_transactions_to_neo4j(db: Session, limit: int = 5000) -> Dict[str, Any]:
    """Pushes normalized transactions and VASP labels to Neo4j if enabled and reachable."""
    settings = get_settings()
    if not settings.NEO4J_ENABLED:
        return {
            "synced": False,
            "engine": "networkx_in_process",
            "message": "Neo4j sync skipped (NEO4J_ENABLED=false). Using in-process NetworkX engine.",
        }

    try:
        import neo4j  # type: ignore
    except ImportError:
        return {
            "synced": False,
            "engine": "networkx_fallback",
            "message": "Python 'neo4j' driver is not installed. Install neo4j>=5.26.0 to enable sync.",
        }

    driver = None
    try:
        driver = neo4j.GraphDatabase.driver(
            settings.NEO4J_URI,
            auth=(settings.NEO4J_USER, settings.NEO4J_PASSWORD),
        )
        driver.verify_connectivity()

        txs = db.query(Transaction).order_by(Transaction.id.asc()).limit(limit).all()
        labels = db.query(VASPAddressLabel).all()

        with driver.session() as session:
            session.run(
                "CREATE CONSTRAINT wallet_key IF NOT EXISTS FOR (w:Wallet) REQUIRE w.node_key IS UNIQUE"
            )
            tx_synced = 0
            for t in txs:
                src_addr = t.from_address.lower() if t.network in ("ethereum", "sepolia", "bsc", "polygon") else t.from_address
                dst_addr = t.to_address.lower() if t.network in ("ethereum", "sepolia", "bsc", "polygon") else t.to_address
                session.run(
                    """
                    MERGE (a:Wallet {node_key: $src_key})
                      SET a.address = $src_addr, a.network = $net
                    MERGE (b:Wallet {node_key: $dst_key})
                      SET b.address = $dst_addr, b.network = $net
                    MERGE (a)-[r:SENT_TO {tx_key: $tx_key}]->(b)
                      SET r.transaction_hash = $tx_hash,
                          r.network = $net,
                          r.asset = $asset,
                          r.amount = $amount,
                          r.timestamp = $ts,
                          r.provenance = $prov,
                          r.provider = $provider,
                          r.case_id = $case_id
                    """,
                    src_key=f"{t.network}:{src_addr}",
                    dst_key=f"{t.network}:{dst_addr}",
                    src_addr=src_addr,
                    dst_addr=dst_addr,
                    tx_key=f"{t.network}:{t.transaction_hash}:{t.log_index}",
                    tx_hash=t.transaction_hash,
                    net=t.network,
                    asset=t.asset_symbol,
                    amount=float(t.amount or 0.0),
                    ts=t.timestamp.isoformat() if t.timestamp else None,
                    prov=t.data_provenance,
                    provider=t.provider,
                    case_id=t.case_id,
                )
                tx_synced += 1

            label_synced = 0
            for lbl in labels:
                vasp_name = lbl.vasp.name if lbl.vasp else "Labeled Entity"
                category = lbl.vasp.category if lbl.vasp else "Service"
                session.run(
                    """
                    MERGE (w:Wallet {node_key: $node_key})
                      SET w.address = $addr, w.network = $net
                    MERGE (v:VASP {name: $vasp_name})
                      SET v.category = $category
                    MERGE (w)-[r:ATTRIBUTED_TO_VASP]->(v)
                      SET r.address_type = $addr_type,
                          r.verification_status = $status,
                          r.source = $source,
                          r.provenance = $prov
                    """,
                    node_key=f"{lbl.network}:{lbl.canonical_address}",
                    addr=lbl.canonical_address,
                    net=lbl.network,
                    vasp_name=vasp_name,
                    category=category,
                    addr_type=lbl.address_type,
                    status=lbl.verification_status,
                    source=lbl.source,
                    prov=lbl.data_provenance,
                )
                label_synced += 1

        return {
            "synced": True,
            "engine": "neo4j",
            "transactions_synced": tx_synced,
            "labels_synced": label_synced,
            "message": f"Synchronized {tx_synced} transactions and {label_synced} entity labels to Neo4j.",
        }
    except Exception as exc:
        return {
            "synced": False,
            "engine": "networkx_fallback",
            "error": str(exc),
            "message": f"Neo4j sync failed: {exc}",
        }
    finally:
        if driver is not None:
            driver.close()
