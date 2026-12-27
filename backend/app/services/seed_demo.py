import hashlib
from datetime import datetime, timedelta, timezone

import base58
from sqlalchemy.orm import Session

from app.attribution.engine import attribute_wallet_to_vasps
from app.blockchain.registry import recalculate_wallet_profile
from app.core.security import hash_password
from app.cryptography.vault import get_crypto_manager
from app.evidence.audit import append_audit_event
from app.evidence.storage import store_encrypted_object
from app.intelligence.correlation import discover_cross_complaint_links
from app.ml.anomaly import score_wallet_anomaly
from app.models.entities import (
    CaseAssignment,
    CaseNote,
    Complaint,
    CrossChainCorrelation,
    EvidenceItem,
    IntegrationRecord,
    InvestigationCase,
    Transaction,
    User,
    VASP,
    VASPAddressLabel,
    Wallet,
)
from app.rag.service import chunk_and_index_document


def _make_valid_tron(tag: str) -> str:
    """Deterministically creates a mathematically valid TRON Base58Check address for DEMO_DATA."""
    digest = hashlib.sha256(f"TRACECHAIN_DEMO_TRON:{tag}".encode()).digest()[:20]
    payload = b"\x41" + digest
    chk = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
    return base58.b58encode(payload + chk).decode("ascii")


def _make_valid_eth(tag: str) -> str:
    """Deterministically creates a valid lowercase 20-byte EVM address for DEMO_DATA."""
    return "0x" + hashlib.sha256(f"TRACECHAIN_DEMO_ETH:{tag}".encode()).hexdigest()[:40]


def seed_demo_data(db: Session) -> None:
    """Idempotent deterministic seeder covering an entire multi-chain cybercrime investigation."""
    if db.query(User).count() > 0:
        return

    now = datetime.now(timezone.utc).replace(microsecond=0)

    # 1. Users (RBAC roles)
    u_senior = User(
        email="priya.sharma@i4c.gov.in.demo", display_name="ACP Priya Sharma",
        badge_id="I4C-SR-104", department="I4C Cyber Forensics Unit (Demo)",
        role="senior_investigator", password_hash=hash_password("TraceChain@2026!"),
    )
    u_inv = User(
        email="arjun.mehta@i4c.gov.in.demo", display_name="Insp. Arjun Mehta",
        badge_id="I4C-IN-219", department="Financial Cybercrime Cell (Demo)",
        role="investigator", password_hash=hash_password("TraceChain@2026!"),
    )
    u_analyst = User(
        email="kavya.nair@i4c.gov.in.demo", display_name="Dr. Kavya Nair",
        badge_id="CIS-FA-087", department="Blockchain Intelligence Lab (Demo)",
        role="forensic_analyst", password_hash=hash_password("TraceChain@2026!"),
    )
    u_auditor = User(
        email="rohan.verma@audit.gov.in.demo", display_name="Rohan Verma",
        badge_id="AUD-012", department="Internal Compliance & Audit (Demo)",
        role="auditor", password_hash=hash_password("TraceChain@2026!"),
    )
    u_admin = User(
        email="admin@tracechain.local", display_name="System Administrator",
        badge_id="SYS-001", department="Platform Operations",
        role="system_admin", password_hash=hash_password("AdminTrace@2026!"),
    )
    db.add_all([u_senior, u_inv, u_analyst, u_auditor, u_admin])
    db.flush()

    # 2. Cases (3 interconnected cybercrime cases)
    c1 = InvestigationCase(
        case_reference="TRC-2026-INV001",
        title="Operation Kestrel — USDT TRC-20 Task & Investment Fraud",
        description=(
            "Victim reported losing INR 4.8 Lakh converted to USDT (TRC-20) across a Telegram-operated "
            "trading task scheme. Funds moved through rapid intermediary splits before interacting with "
            "a known exchange deposit cluster and cross-chain bridge."
        ),
        fraud_category="Investment / Crypto Task Fraud",
        estimated_loss_display="₹4,80,000 (~5,750 USDT)",
        status="UNDER_INVESTIGATION",
        priority="CRITICAL",
        data_provenance="DEMO_DATA",
        created_by=u_senior.id,
        assigned_to=u_inv.id,
    )
    c2 = InvestigationCase(
        case_reference="TRC-2026-INV002",
        title="Digital Arrest Impersonation — Multi-Hop ETH/ERC-20 Laundering",
        description=(
            "Complainant transferred ETH and USDT-ERC20 under duress after impersonators posing as "
            "law enforcement claimed parcel seizure. On-chain trace overlaps with intermediary cluster from INV001."
        ),
        fraud_category="Impersonation / Digital Arrest",
        estimated_loss_display="₹12,50,000 (~4.6 ETH + 8,200 USDT)",
        status="PENDING_REVIEW",
        priority="HIGH",
        data_provenance="DEMO_DATA",
        created_by=u_senior.id,
        assigned_to=u_senior.id,  # intentionally NOT assigned to Insp. Arjun to demonstrate ABAC redaction!
    )
    c3 = InvestigationCase(
        case_reference="TRC-2026-INV003",
        title="Phishing Wallet Drainer — Shared TRON Consolidation Hub",
        description=(
            "Multiple victims signed malicious approvals. Drained TRC-20 USDT routed into the same "
            "consolidation address seen in Operation Kestrel."
        ),
        fraud_category="Phishing / Wallet Drainer",
        estimated_loss_display="₹7,20,000 (~8,600 USDT)",
        status="UNDER_INVESTIGATION",
        priority="HIGH",
        data_provenance="DEMO_DATA",
        created_by=u_senior.id,
        assigned_to=u_analyst.id,
    )
    db.add_all([c1, c2, c3])
    db.flush()

    db.add_all([
        CaseAssignment(case_id=c1.id, user_id=u_inv.id, assigned_by=u_senior.id),
        CaseAssignment(case_id=c1.id, user_id=u_analyst.id, assigned_by=u_senior.id),
        CaseAssignment(case_id=c2.id, user_id=u_senior.id, assigned_by=u_senior.id),
        CaseAssignment(case_id=c3.id, user_id=u_analyst.id, assigned_by=u_senior.id),
        CaseAssignment(case_id=c3.id, user_id=u_inv.id, assigned_by=u_senior.id),
    ])

    db.add_all([
        CaseNote(case_id=c1.id, author_id=u_inv.id, content="Confirmed victim screenshot matches TRC-20 transfer to Collector Wallet A. Rapid split observed within 18 minutes.", note_type="observation"),
        CaseNote(case_id=c1.id, author_id=u_analyst.id, content="Prepared draft SAHYOG Sec. 79(3)(b) review package for Telegram bot infrastructure. Pending ACP approval.", note_type="action"),
        CaseNote(case_id=c2.id, author_id=u_senior.id, content="Cross-case link pending confirmation with INV001 bridge destination wallet.", note_type="review"),
    ])

    # 3. Valid Deterministic Demo Wallet Addresses
    t_victim1 = _make_valid_tron("victim_1")
    t_suspect1 = _make_valid_tron("suspect_collector_a")
    t_inter1 = _make_valid_tron("intermediary_b")
    t_inter2 = _make_valid_tron("intermediary_c")
    t_hub = _make_valid_tron("shared_consolidation_hub")
    t_vasp_a = _make_valid_tron("exchange_alpha_deposit")
    t_vasp_b = _make_valid_tron("exchange_beta_hot")
    t_victim3 = _make_valid_tron("victim_3_phish")

    e_victim2 = _make_valid_eth("victim_2_arrest")
    e_suspect2 = _make_valid_eth("suspect_eth_a")
    e_bridge = _make_valid_eth("cross_chain_bridge")
    e_vasp_c = _make_valid_eth("exchange_gamma_deposit")
    e_dex = _make_valid_eth("dex_router")

    # 4. VASP Intelligence Registry (clearly marked DEMO_DATA!)
    v_alpha = VASP(
        name="AlphaGlobal Exchange (Demo Ref)", category="Exchange", jurisdiction="Global / Offshore",
        fiu_ind_status="Demo Record — Verify Live Registry",
        description="Illustrative VASP record for offline attribution demonstration.",
        lawful_disclosure_contact="compliance-requests@alphaglobal-demo.example",
    )
    v_beta = VASP(
        name="BharatCoin VASP (Demo Ref)", category="Exchange", jurisdiction="India",
        fiu_ind_status="FIU-IND Registered (Demo Placeholder)",
        description="Illustrative domestic exchange entity for lawful disclosure workflow demo.",
        lawful_disclosure_contact="lea-desk@bharatcoin-demo.example",
    )
    v_gamma = VASP(
        name="EuroCustody Exchange (Demo Ref)", category="Custodial Wallet", jurisdiction="EU",
        fiu_ind_status="Foreign VASP — MLAT/Channel Required",
        description="Illustrative foreign custodial exchange endpoint.",
        lawful_disclosure_contact="law-enforcement@eurocustody-demo.example",
    )
    v_bridge = VASP(
        name="CrossChain Bridge Pool (Demo Ref)", category="Bridge", jurisdiction="Decentralized Protocol",
        fiu_ind_status="Protocol Smart Contract",
        description="Cross-chain lock-and-mint liquidity bridge contract (demo reference).",
    )
    db.add_all([v_alpha, v_beta, v_gamma, v_bridge])
    db.flush()

    db.add_all([
        VASPAddressLabel(
            vasp_id=v_alpha.id, wallet_address=t_vasp_a, canonical_address=t_vasp_a, network="tron",
            address_type="deposit_wallet", associated_service="USDT TRC-20 Deposit Sweep Cluster",
            source="TRACECHAIN Demo TagPack v1", source_reference="demo://tagpack/tron/alpha-001",
            verification_status="STRONGLY_SUPPORTED",
            confidence_basis="Multiple corroborating sweep transactions consistent with deposit-forwarding behavior (DEMO DATA).",
            data_provenance="DEMO_DATA", reviewed_by=u_analyst.id,
            notes="Customer account identity requires lawful disclosure from AlphaGlobal Exchange.",
        ),
        VASPAddressLabel(
            vasp_id=v_beta.id, wallet_address=t_vasp_b, canonical_address=t_vasp_b, network="tron",
            address_type="hot_wallet", associated_service="TRC-20 Withdrawal/Deposit Hot Wallet",
            source="Published Demo Disclosure Directory", source_reference="demo://tagpack/tron/bharat-hot",
            verification_status="VERIFIED",
            confidence_basis="Directly documented in published service disclosure (DEMO DATA).",
            data_provenance="DEMO_DATA", reviewed_by=u_senior.id,
        ),
        VASPAddressLabel(
            vasp_id=v_gamma.id, wallet_address=e_vasp_c, canonical_address=e_vasp_c, network="ethereum",
            address_type="deposit_wallet", associated_service="ERC-20 Custodial Deposit",
            source="TRACECHAIN Demo TagPack v1", source_reference="demo://tagpack/eth/gamma-002",
            verification_status="PROBABLE",
            confidence_basis="Heuristic sweep timing match; secondary verification pending (DEMO DATA).",
            data_provenance="DEMO_DATA", reviewed_by=u_analyst.id,
        ),
        VASPAddressLabel(
            vasp_id=v_bridge.id, wallet_address=e_bridge, canonical_address=e_bridge, network="ethereum",
            address_type="bridge_contract", associated_service="ETH-TRON Relayer Contract",
            source="Contract Registry (Demo)", source_reference="demo://contracts/bridge-eth-tron",
            verification_status="VERIFIED",
            confidence_basis="Verified protocol contract bytecode signature (DEMO DATA).",
            data_provenance="DEMO_DATA", reviewed_by=u_analyst.id,
        ),
    ])
    db.flush()

    # 5. Wallets
    wallets = [
        Wallet(address=t_victim1, canonical_address=t_victim1, network="tron", case_id=c1.id, role_hint="victim", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_suspect1, canonical_address=t_suspect1, network="tron", case_id=c1.id, role_hint="suspect", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_inter1, canonical_address=t_inter1, network="tron", case_id=c1.id, role_hint="intermediary", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_inter2, canonical_address=t_inter2, network="tron", case_id=c1.id, role_hint="intermediary", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_hub, canonical_address=t_hub, network="tron", case_id=c1.id, role_hint="intermediary", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_vasp_a, canonical_address=t_vasp_a, network="tron", case_id=c1.id, role_hint="vasp", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_vasp_b, canonical_address=t_vasp_b, network="tron", case_id=c3.id, role_hint="vasp", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=t_victim3, canonical_address=t_victim3, network="tron", case_id=c3.id, role_hint="victim", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=e_victim2, canonical_address=e_victim2, network="ethereum", case_id=c2.id, role_hint="victim", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=e_suspect2, canonical_address=e_suspect2, network="ethereum", case_id=c2.id, role_hint="suspect", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=e_bridge, canonical_address=e_bridge, network="ethereum", case_id=c2.id, role_hint="bridge", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
        Wallet(address=e_vasp_c, canonical_address=e_vasp_c, network="ethereum", case_id=c2.id, role_hint="vasp", provider="demo_seed_v1", data_provenance="DEMO_DATA"),
    ]
    db.add_all(wallets)
    db.flush()

    # 6. Normalized Transactions (coherent multi-hop graph + rapid splitting + cross-case hub!)
    USDT_TRON = "TR7NHqjeKQxGTCi8q8ZY4pL8otSzgjLj6t"
    USDT_ETH = "0xdac17f958d2ee523a2206206994597c13d831ec7"

    def h(label: str, prefix_0x: bool = False) -> str:
        d = hashlib.sha256(f"TRACECHAIN_DEMO_TX:{label}".encode()).hexdigest()
        return f"0x{d}" if prefix_0x else d

    demo_txs = [
        # Case 1 (TRON USDT rapid split -> intermediaries -> hub -> Exchange Alpha)
        Transaction(transaction_hash=h("c1_tx1"), network="tron", chain_id="tron-mainnet", block_number=68420110, timestamp=now - timedelta(days=5, hours=6), from_address=t_victim1, to_address=t_suspect1, asset_symbol="USDT", asset_contract=USDT_TRON, amount=5750.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id, raw_data={"demo_note": "Initial victim transfer reported in INV001"}),
        Transaction(transaction_hash=h("c1_tx2"), network="tron", chain_id="tron-mainnet", block_number=68420412, timestamp=now - timedelta(days=5, hours=5, minutes=42), from_address=t_suspect1, to_address=t_inter1, asset_symbol="USDT", asset_contract=USDT_TRON, amount=2400.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),
        Transaction(transaction_hash=h("c1_tx3"), network="tron", chain_id="tron-mainnet", block_number=68420438, timestamp=now - timedelta(days=5, hours=5, minutes=39), from_address=t_suspect1, to_address=t_inter2, asset_symbol="USDT", asset_contract=USDT_TRON, amount=2150.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),
        Transaction(transaction_hash=h("c1_tx4"), network="tron", chain_id="tron-mainnet", block_number=68420490, timestamp=now - timedelta(days=5, hours=5, minutes=34), from_address=t_suspect1, to_address=t_hub, asset_symbol="USDT", asset_contract=USDT_TRON, amount=1190.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),
        Transaction(transaction_hash=h("c1_tx5"), network="tron", chain_id="tron-mainnet", block_number=68421005, timestamp=now - timedelta(days=5, hours=4, minutes=10), from_address=t_inter1, to_address=t_hub, asset_symbol="USDT", asset_contract=USDT_TRON, amount=2380.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),
        Transaction(transaction_hash=h("c1_tx6"), network="tron", chain_id="tron-mainnet", block_number=68421111, timestamp=now - timedelta(days=5, hours=3, minutes=55), from_address=t_inter2, to_address=t_vasp_a, asset_symbol="USDT", asset_contract=USDT_TRON, amount=2140.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),
        Transaction(transaction_hash=h("c1_tx7"), network="tron", chain_id="tron-mainnet", block_number=68422090, timestamp=now - timedelta(days=5, hours=1, minutes=20), from_address=t_hub, to_address=t_vasp_a, asset_symbol="USDT", asset_contract=USDT_TRON, amount=6800.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),
        Transaction(transaction_hash=h("c1_tx8"), network="tron", chain_id="tron-mainnet", block_number=68422115, timestamp=now - timedelta(days=4, hours=22), from_address=t_suspect1, to_address=t_vasp_b, asset_symbol="TRX", amount=1450.0, fee=1.1, transaction_type="native_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c1.id),

        # Case 3 (Phishing drainer sharing consolidation hub t_hub!)
        Transaction(transaction_hash=h("c3_tx1"), network="tron", chain_id="tron-mainnet", block_number=68499001, timestamp=now - timedelta(days=3, hours=10), from_address=t_victim3, to_address=t_hub, asset_symbol="USDT", asset_contract=USDT_TRON, amount=8600.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c3.id),
        Transaction(transaction_hash=h("c3_tx2"), network="tron", chain_id="tron-mainnet", block_number=68499400, timestamp=now - timedelta(days=3, hours=8), from_address=t_hub, to_address=t_vasp_b, asset_symbol="USDT", asset_contract=USDT_TRON, amount=5200.0, fee=0.0, transaction_type="trc20_transfer", provider="demo_trongrid_v1", data_provenance="DEMO_DATA", case_id=c3.id),

        # Case 2 (Ethereum Digital Arrest -> DEX/Suspect -> Bridge -> Exchange Gamma)
        Transaction(transaction_hash=h("c2_tx1", True), network="ethereum", chain_id="1", block_number=21480112, timestamp=now - timedelta(days=4, hours=7), from_address=e_victim2, to_address=e_suspect2, asset_symbol="ETH", amount=4.6, fee=0.0021, transaction_type="native_transfer", provider="demo_blockscout_v2", data_provenance="DEMO_DATA", case_id=c2.id),
        Transaction(transaction_hash=h("c2_tx2", True), network="ethereum", chain_id="1", block_number=21480350, timestamp=now - timedelta(days=4, hours=6), from_address=e_victim2, to_address=e_suspect2, asset_symbol="USDT", asset_contract=USDT_ETH, amount=8200.0, fee=0.0032, transaction_type="erc20_transfer", provider="demo_blockscout_v2", data_provenance="DEMO_DATA", case_id=c2.id),
        Transaction(transaction_hash=h("c2_tx3", True), network="ethereum", chain_id="1", block_number=21480900, timestamp=now - timedelta(days=4, hours=4), from_address=e_suspect2, to_address=e_bridge, asset_symbol="USDT", asset_contract=USDT_ETH, amount=5000.0, fee=0.0044, transaction_type="bridge_deposit", provider="demo_blockscout_v2", data_provenance="DEMO_DATA", case_id=c2.id),
        Transaction(transaction_hash=h("c2_tx4", True), network="ethereum", chain_id="1", block_number=21481020, timestamp=now - timedelta(days=4, hours=3, minutes=30), from_address=e_suspect2, to_address=e_dex, asset_symbol="ETH", amount=2.1, fee=0.0039, transaction_type="contract_call", provider="demo_blockscout_v2", data_provenance="DEMO_DATA", case_id=c2.id),
        Transaction(transaction_hash=h("c2_tx5", True), network="ethereum", chain_id="1", block_number=21481400, timestamp=now - timedelta(days=4, hours=2), from_address=e_suspect2, to_address=e_vasp_c, asset_symbol="USDT", asset_contract=USDT_ETH, amount=3150.0, fee=0.0028, transaction_type="erc20_transfer", provider="demo_blockscout_v2", data_provenance="DEMO_DATA", case_id=c2.id),
    ]
    db.add_all(demo_txs)
    db.flush()

    # 7. Cross-Chain Bridge Correlation (ETH -> TRON)
    db.add(CrossChainCorrelation(
        case_id=c2.id,
        bridge_protocol="CrossChain Bridge Pool (Demo Ref)",
        source_network="ethereum",
        source_tx_hash=h("c2_tx3", True),
        source_address=e_suspect2,
        source_asset="USDT",
        source_amount=5000.0,
        source_timestamp=now - timedelta(days=4, hours=4),
        destination_network="tron",
        destination_tx_hash=h("c1_tx7"),
        destination_address=t_hub,
        destination_asset="USDT",
        destination_amount=4982.5,
        destination_timestamp=now - timedelta(days=4, hours=3, minutes=41),
        protocol_message_id="MSG-DEMO-774129-ETH-TRON",
        correlation_status="PROBABLE",
        signals=[
            "Source tx interacted with documented bridge contract address (demo registry).",
            "Fee-adjusted amount difference (0.35%) consistent with relayer fee schedule.",
            "Settlement latency of 19 min falls inside protocol settlement window.",
        ],
        limitations=[
            "Asynchronous liquidity-pool settlement means relayer message proof must be independently verified on destination chain.",
            "DEMO DATA record — illustrative workflow only.",
        ],
        data_provenance="DEMO_DATA",
    ))

    # 8. Complaint Record + Vaulted Encrypted Evidence
    complaint_text = (
        f"NCRP Ref: NCRP-2026-DEMO-8812\n"
        f"Date: {(now - timedelta(days=5)).strftime('%Y-%m-%d')}\n"
        f"I was added to a VIP crypto trading Telegram group and promised high daily returns. "
        f"I transferred INR 4,80,000 converted to 5,750 USDT on the TRON (TRC-20) network to suspicious wallet "
        f"{t_suspect1}. The transaction reference is {h('c1_tx1')}."
    )
    stored = store_encrypted_object(complaint_text.encode("utf-8"), category="complaints", extension=".txt")
    crypto = get_crypto_manager()
    ev_ref = "EV-DEMO-0001"
    manifest = {
        "evidence_ref": ev_ref,
        "case_id": c1.id,
        "evidence_type": "complaint_doc",
        "sha256_hash": stored["sha256_hash"],
        "original_filename": "demo_complaint_inv001.txt",
        "collected_by": u_inv.email,
        "collection_source": "demo_seed_v1",
    }
    sig = crypto.sign_manifest(manifest)

    db.add(Complaint(
        external_reference="NCRP-2026-DEMO-8812",
        source="demo_ncrp_intake",
        case_id=c1.id,
        uploaded_by=u_inv.id,
        original_filename="demo_complaint_inv001.txt",
        document_reference=stored["file_reference"],
        sha256_hash=stored["sha256_hash"],
        raw_text=complaint_text,
        extracted_data={
            "fraud_category": "Investment / Crypto Task Fraud",
            "networks_detected": ["tron"],
            "assets_mentioned": ["USDT"],
            "amounts_mentioned": ["INR 4,80,000", "5,750 USDT"],
            "wallets": [{"address": t_suspect1, "network": "tron", "valid": True, "checksum_valid": True}],
        },
        confirmed_data={"case_id": c1.id, "confirmed_by": u_inv.email},
        processing_status="CONFIRMED",
        data_provenance="DEMO_DATA",
    ))
    db.add(EvidenceItem(
        evidence_ref=ev_ref,
        case_id=c1.id,
        title="Complaint Statement — Operation Kestrel (DEMO)",
        evidence_type="complaint_doc",
        original_filename="demo_complaint_inv001.txt",
        storage_backend=stored["storage_backend"],
        file_reference=stored["file_reference"],
        content_type="text/plain",
        size_bytes=stored["size_bytes"],
        sha256_hash=stored["sha256_hash"],
        encryption_metadata=stored["encryption_metadata"],
        manifest=manifest,
        signature=sig,
        signing_key_fingerprint=crypto.key_fingerprint,
        collection_source="demo_seed_v1",
        collected_by=u_inv.id,
        verification_status="INTEGRITY VERIFIED",
        last_verified_at=now,
        data_provenance="DEMO_DATA",
    ))

    # 9. Seed RAG Knowledge Base (global procedural policy + case-scoped complaint)
    chunk_and_index_document(
        db, document_id="policy-vasp-disclosure",
        document_title="SOP: Lawful Disclosure Requests to VASPs (India)",
        text=(
            "Before issuing a disclosure or freezing request to a Virtual Asset Service Provider (VASP), "
            "the investigating officer must preserve complete transaction provenance (tx hash, network, block number, "
            "timestamp, retrieval source, and SHA-256 hash of supporting snapshots). Identifying a deposit address "
            "or hot wallet does NOT identify the real-world customer. Requests must be routed through authorized "
            "channels under applicable CrPC/BNSS provisions and FIU-IND/LEA nodal contacts."
        ),
        access_scope="global_policy", source_type="guideline", page_reference="p.4", section="Sec 3.2 VASP Requests",
    )
    chunk_and_index_document(
        db, document_id="policy-sahyog-scope",
        document_title="Government Portal Boundary Guide — NCRP, SAHYOG & Samanvaya",
        text=(
            "SAHYOG is specifically designed to route notices under Section 79(3)(b) of the IT Act, 2000 from "
            "authorized agencies to IT intermediaries for removal or disabling of unlawful online content. "
            "SAHYOG must NOT be treated as a general cybercrime complaint database or an automated crypto asset "
            "freezing API. NCRP handles citizen cybercrime complaint reporting, while Samanvaya supports authorized "
            "interstate LEA analytics and linkages."
        ),
        access_scope="global_policy", source_type="guideline", page_reference="p.2", section="Sec 1.4 Portal Roles",
    )
    chunk_and_index_document(
        db, document_id="demo-comp-c1",
        document_title="demo_complaint_inv001.txt",
        text=complaint_text,
        case_id=c1.id, access_scope="case", source_type="complaint_doc", page_reference="p.1",
    )
    chunk_and_index_document(
        db, document_id="demo-comp-c2-restricted",
        document_title="restricted_complaint_inv002.txt",
        text=(
            "CONFIDENTIAL CASE INV002: Victim coerced via impersonation video call claiming CBI customs parcel. "
            "Loss of 4.6 ETH and 8,200 USDT ERC-20 sent from " + e_victim2 + " to " + e_suspect2 + "."
        ),
        case_id=c2.id, access_scope="case", source_type="complaint_doc", page_reference="p.1",
    )

    # 10. Seed Government Integration Demo Records
    db.add(IntegrationRecord(
        integration_type="sahyog", case_id=c1.id, external_reference="SAHYOG-DEMO-0091",
        direction="outbound_draft", status="PENDING_APPROVAL", mode="DEMO_MODE",
        source="tracechain_sahyog_draft_builder_v1",
        payload={
            "legal_framework": "Information Technology Act, 2000 — Section 79(3)(b) (Draft for Officer Review)",
            "intermediary_name": "Messaging Intermediary (Demo)",
            "summary": "Request review of unlawful fraudulent investment solicitation channel linked to Case TRC-2026-INV001.",
            "flagged_urls_or_handles": ["https://t.me/demo-vip-crypto-returns-placeholder"],
            "auto_submitted": False,
        },
        response_metadata={"notice": "DRAFT ONLY — Simulated SAHYOG workflow awaiting authorized officer approval."},
        created_by=u_inv.id,
    ))
    db.add(IntegrationRecord(
        integration_type="ncrp", case_id=c1.id, external_reference="NCRP-2026-DEMO-8812",
        direction="inbound", status="SYNCED_DEMO", mode="DEMO_MODE",
        source="simulated_ncrp_connector_v1",
        payload={"complaint_category": "Cryptocurrency Investment Fraud"},
        response_metadata={"notice": "SIMULATED INTAKE — Official NCRP API credentials not connected."},
        created_by=u_inv.id,
    ))

    db.flush()

    # 11. Recalculate wallet profiles, run real VASP attribution, ML scoring & cross-complaint discovery!
    for w in wallets:
        recalculate_wallet_profile(db, w)
        if w.role_hint in ("suspect", "intermediary"):
            attribute_wallet_to_vasps(db, w, case_id=w.case_id, max_hops=4, persist=True)
            score_wallet_anomaly(db, w, case_id=w.case_id, persist=True)

    discover_cross_complaint_links(db)

    # 12. Append initial signed tamper-evident audit ledger entries
    append_audit_event(db, action="SYSTEM_INITIALIZED", actor_email="system", resource_type="system", event_data={"demo_mode": True, "version": "1.0.0"})
    append_audit_event(db, action="DEMO_DATASET_SEEDED", actor_id=u_admin.id, actor_email=u_admin.email, resource_type="seed", event_data={"cases": 3, "wallets": len(wallets), "transactions": len(demo_txs)})
    append_audit_event(db, action="EVIDENCE_VAULTED", actor_id=u_inv.id, actor_email=u_inv.email, case_id=c1.id, resource_type="evidence", resource_id=ev_ref, event_data={"sha256": stored["sha256_hash"]}, commit=True)
