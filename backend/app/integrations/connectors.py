from datetime import datetime, timezone
import uuid
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.integrations.sahyog_client import SahyogAPIClient
from app.models.entities import IntegrationRecord, InvestigationCase


async def get_connector_statuses_live() -> List[Dict[str, Any]]:
    settings = get_settings()
    sahyog_health = await SahyogAPIClient().check_gateway_health()
    statuses = get_connector_statuses()
    for c in statuses:
        if c["id"] == "sahyog":
            c["status"] = sahyog_health["status"]
            c["gateway_url"] = sahyog_health.get("gateway_url", settings.SAHYOG_API_BASE)
            c["gateway_reachable"] = sahyog_health["reachable"]
            c["mode"] = settings.SAHYOG_MODE.upper()
            c["api_configured"] = bool(settings.SAHYOG_API_BASE and settings.SAHYOG_API_KEY)
            if sahyog_health["reachable"] and settings.SAHYOG_MODE == "sandbox":
                c["boundary_note"] = (
                    "Connected over REAL HMAC-SHA256 signed HTTP to local SAHYOG API Gateway Sandbox (:8100). "
                    "NOT connected to production sahyog.mha.gov.in — swap env vars when officially onboarded by MHA/I4C."
                )
        elif c["id"] == "ethereum_blockchain" and settings.ETHERSCAN_API_KEY:
            c["name"] = "Ethereum & Polygon Public Data (Etherscan V2 API)"
            c["api_configured"] = True
            c["requires_manual_setup"] = "Configured via ETHERSCAN_API_KEY in .env (live history active for Ethereum + Polygon)."
    return statuses


def get_connector_statuses() -> List[Dict[str, Any]]:
    settings = get_settings()
    return [
        {
            "id": "ncrp",
            "name": "NCRP (National Cyber Crime Reporting Portal)",
            "purpose": "Authorized complaint intake metadata ingestion (when official API credentials exist).",
            "boundary_note": "Simulated DEMO connector. Does NOT scrape restricted government portals.",
            "status": "CONNECTED" if (settings.NCRP_MODE == "live" and settings.NCRP_API_BASE and settings.NCRP_API_KEY) else "DEMO MODE",
            "mode": settings.NCRP_MODE.upper(),
            "api_configured": bool(settings.NCRP_API_BASE and settings.NCRP_API_KEY),
            "requires_manual_setup": "Official MHA/I4C API specification, mTLS/OAuth credentials, and authorization required.",
        },
        {
            "id": "sahyog",
            "name": "SAHYOG (Section 79(3)(b) IT Act Notice Portal)",
            "purpose": "Notice coordination workflow from authorized agencies to IT intermediaries concerning unlawful online content.",
            "boundary_note": "NOT a general complaint database or crypto wallet tracing API. Does NOT automatically freeze cryptocurrency assets. All draft notices require authorized human officer approval.",
            "status": "CONNECTED" if (settings.SAHYOG_MODE == "live" and settings.SAHYOG_API_BASE and settings.SAHYOG_API_KEY) else "DEMO MODE",
            "mode": settings.SAHYOG_MODE.upper(),
            "api_configured": bool(settings.SAHYOG_API_BASE and settings.SAHYOG_API_KEY),
            "requires_manual_setup": "Official authorized agency onboarding, signing credentials, and supported API endpoint required.",
        },
        {
            "id": "samanvaya",
            "name": "Samanvaya (Interstate LEA Intelligence Platform)",
            "purpose": "Extensible boundary for authorized interstate cybercrime analytics and intelligence linkages.",
            "boundary_note": "Configuration boundary only in prototype. Never bypasses portal authentication.",
            "status": "CONNECTED" if (settings.SAMANVAYA_MODE == "live" and settings.SAMANVAYA_API_BASE and settings.SAMANVAYA_API_KEY) else "CONFIGURATION REQUIRED",
            "mode": settings.SAMANVAYA_MODE.upper(),
            "api_configured": bool(settings.SAMANVAYA_API_BASE and settings.SAMANVAYA_API_KEY),
            "requires_manual_setup": "Official LEA API documentation and agency authorization required.",
        },
        {
            "id": "ethereum_blockchain",
            "name": "Ethereum Public Data (Blockscout V2 / Etherscan V2 / RPC)",
            "purpose": "Live public Ethereum & ERC-20 transaction retrieval.",
            "boundary_note": "Uses public read-only blockchain APIs. Set ETHERSCAN_API_KEY or Alchemy RPC for higher rate limits.",
            "status": "CONNECTED" if settings.ENABLE_LIVE_BLOCKCHAIN_APIS else "UNAVAILABLE",
            "mode": "LIVE" if settings.ENABLE_LIVE_BLOCKCHAIN_APIS else "DISABLED",
            "api_configured": bool(settings.ETHERSCAN_API_KEY),
            "requires_manual_setup": "Optional: add ETHERSCAN_API_KEY or ETHEREUM_RPC_URL in backend .env.",
        },
        {
            "id": "tron_trongrid",
            "name": "TRON Public Data (TronGrid API)",
            "purpose": "Live public TRX & TRC-20 (USDT) transaction retrieval.",
            "boundary_note": "Works without key under anonymous limits; add TRONGRID_API_KEY for sustained queries.",
            "status": "CONNECTED" if settings.ENABLE_LIVE_BLOCKCHAIN_APIS else "UNAVAILABLE",
            "mode": "LIVE" if settings.ENABLE_LIVE_BLOCKCHAIN_APIS else "DISABLED",
            "api_configured": bool(settings.TRONGRID_API_KEY),
            "requires_manual_setup": "Optional: register free key at trongrid.io and set TRONGRID_API_KEY in .env.",
        },
        {
            "id": "bitcoin_mempool",
            "name": "Bitcoin Public Data (Mempool.space / Esplora)",
            "purpose": "Live read-only Bitcoin UTXO transaction inspection.",
            "boundary_note": "Read-only public API; no key required.",
            "status": "CONNECTED" if settings.ENABLE_LIVE_BLOCKCHAIN_APIS else "UNAVAILABLE",
            "mode": "LIVE" if settings.ENABLE_LIVE_BLOCKCHAIN_APIS else "DISABLED",
            "api_configured": True,
            "requires_manual_setup": "None required for basic read-only UTXO queries.",
        },
    ]


def simulate_ncrp_sync(db: Session, user) -> IntegrationRecord:
    ref = f"NCRP-DEMO-{uuid.uuid4().hex[:8].upper()}"
    rec = IntegrationRecord(
        integration_type="ncrp",
        external_reference=ref,
        direction="sync",
        status="SYNCED_DEMO",
        mode="DEMO_MODE",
        source="simulated_ncrp_connector_v1",
        payload={"query_window": "last_24h", "requested_by": user.email},
        response_metadata={
            "notice": "SIMULATED RESPONSE — No live NCRP portal was contacted.",
            "records_available": 2,
            "sample_refs": ["NCRP-2026-884102 (Demo)", "NCRP-2026-884199 (Demo)"],
            "synced_at": datetime.now(timezone.utc).isoformat(),
        },
        created_by=user.id,
    )
    db.add(rec)
    db.flush()
    return rec


def create_sahyog_draft_package(
    db: Session,
    user,
    case: InvestigationCase,
    intermediary_name: str,
    notice_summary: str,
    content_urls: List[str],
) -> IntegrationRecord:
    """Prepares a human-review draft package referencing IT Act Sec. 79(3)(b). NEVER auto-submits."""
    ref = f"SAHYOG-DRAFT-{uuid.uuid4().hex[:8].upper()}"
    rec = IntegrationRecord(
        integration_type="sahyog",
        case_id=case.id,
        external_reference=ref,
        direction="outbound_draft",
        status="PENDING_APPROVAL",
        mode="DEMO_MODE",
        source="tracechain_sahyog_draft_builder_v1",
        payload={
            "legal_framework": "Information Technology Act, 2000 — Section 79(3)(b) (Draft for Officer Review)",
            "case_reference": case.case_reference,
            "intermediary_name": intermediary_name,
            "summary": notice_summary,
            "flagged_urls_or_handles": content_urls,
            "auto_submitted": False,
        },
        response_metadata={
            "notice": "DRAFT ONLY — Requires Senior Investigator / Authorized Officer approval. Simulated connector; nothing transmitted externally.",
            "workflow_state": "AWAITING_HUMAN_APPROVAL",
        },
        created_by=user.id,
    )
    db.add(rec)
    db.flush()
    return rec
