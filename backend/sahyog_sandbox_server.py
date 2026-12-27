"""Standalone SAHYOG API Gateway Sandbox Server (Port 8100).

IMPORTANT: This is an independent local HTTP API server implementing the exact
contract of a bidirectional LEA SAHYOG integration (HMAC-SHA256 signing,
API-Key auth, Idempotency-Key deduplication, ticket lifecycle, VASP disclosure
package receipt, and live inbound webhook dispatch into TRACECHAIN :8000).

It does NOT connect to or impersonate the restricted production government
portal (sahyog.mha.gov.in). Swap SAHYOG_API_BASE + credentials in .env when
officially onboarded by MHA / I4C.
"""
import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

import httpx
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

SANDBOX_API_KEY = os.getenv("SAHYOG_API_KEY", "tc-sahyog-sandbox-key-2026")
SANDBOX_HMAC_SECRET = os.getenv("SAHYOG_HMAC_SECRET", "tc-sahyog-sandbox-hmac-secret-change-in-prod")
TRACECHAIN_WEBHOOK_URL = os.getenv(
    "TRACECHAIN_WEBHOOK_URL",
    "http://127.0.0.1:8000/api/v1/integrations/sahyog/webhook/report-wallet",
)
TRACECHAIN_WEBHOOK_SECRET = os.getenv(
    "SAHYOG_WEBHOOK_SECRET",
    "tc-sahyog-inbound-webhook-secret-change-in-prod",
)

app = FastAPI(
    title="SAHYOG API Gateway Sandbox (Local Contract Server)",
    description="Standalone HMAC-authenticated HTTP sandbox simulating bidirectional SAHYOG <-> TRACECHAIN API integration for PS 26182.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# In-memory sandbox store (persists for lifetime of sandbox process)
TICKETS: Dict[str, Dict[str, Any]] = {}
DISCLOSURE_REQUESTS: Dict[str, Dict[str, Any]] = {}
IDEMPOTENCY_MAP: Dict[str, str] = {}


def _verify_auth(body_bytes: bytes, api_key: Optional[str], timestamp: Optional[str], signature: Optional[str]):
    if api_key != SANDBOX_API_KEY:
        raise HTTPException(status_code=401, detail="Invalid X-API-Key.")
    if not timestamp or not signature:
        raise HTTPException(status_code=401, detail="Missing X-SAHYOG-Timestamp or X-SAHYOG-Signature.")
    try:
        if abs(int(time.time()) - int(timestamp)) > 300:
            raise HTTPException(status_code=401, detail="Request timestamp expired (replay protection).")
    except ValueError:
        raise HTTPException(status_code=401, detail="Invalid timestamp header.")
    expected = hmac.new(
        SANDBOX_HMAC_SECRET.encode("utf-8"),
        timestamp.encode("utf-8") + b"." + body_bytes,
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(expected, signature.strip().lower()):
        raise HTTPException(status_code=401, detail="HMAC-SHA256 signature verification failed.")


@app.get("/api/v1/health")
def health():
    return {
        "status": "ok",
        "service": "SAHYOG API Gateway Sandbox (NOT Production MHA Portal)",
        "tickets_count": len(TICKETS),
        "disclosure_requests_count": len(DISCLOSURE_REQUESTS),
        "auth": "X-API-Key + HMAC-SHA256 + Replay Protection",
    }


@app.post("/api/v1/disclosure-requests")
async def receive_disclosure_request(
    request: Request,
    x_api_key: Optional[str] = Header(default=None),
    x_sahyog_timestamp: Optional[str] = Header(default=None),
    x_sahyog_signature: Optional[str] = Header(default=None),
    x_idempotency_key: Optional[str] = Header(default=None),
):
    body = await request.body()
    _verify_auth(body, x_api_key, x_sahyog_timestamp, x_sahyog_signature)

    if x_idempotency_key and x_idempotency_key in IDEMPOTENCY_MAP:
        existing_id = IDEMPOTENCY_MAP[x_idempotency_key]
        return {"duplicate": True, "ticket": DISCLOSURE_REQUESTS[existing_id]}

    payload = json.loads(body.decode("utf-8"))
    ticket_id = f"SHG-SBX-{uuid.uuid4().hex[:8].upper()}"
    record = {
        "ticket_id": ticket_id,
        "status": "RECEIVED_BY_SANDBOX_GATEWAY",
        "routing_status": "PENDING_INTERMEDIARY_DISPATCH_SIM",
        "received_at": datetime.now(timezone.utc).isoformat(),
        "environment": "SANDBOX_CONTRACT_SERVER",
        "disclaimer": "Local sandbox HTTP gateway — no notice was transmitted to production sahyog.mha.gov.in.",
        "payload": payload,
    }
    DISCLOSURE_REQUESTS[ticket_id] = record
    TICKETS[ticket_id] = record
    if x_idempotency_key:
        IDEMPOTENCY_MAP[x_idempotency_key] = ticket_id
    return {"duplicate": False, "ticket": record}


@app.post("/api/v1/tickets/{ticket_id}/attribution")
async def receive_attribution_callback(
    ticket_id: str,
    request: Request,
    x_api_key: Optional[str] = Header(default=None),
    x_sahyog_timestamp: Optional[str] = Header(default=None),
    x_sahyog_signature: Optional[str] = Header(default=None),
):
    body = await request.body()
    _verify_auth(body, x_api_key, x_sahyog_timestamp, x_sahyog_signature)
    payload = json.loads(body.decode("utf-8"))
    rec = TICKETS.setdefault(ticket_id, {
        "ticket_id": ticket_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
    })
    rec["attribution_result"] = payload
    rec["status"] = "ATTRIBUTION_RECEIVED"
    rec["updated_at"] = datetime.now(timezone.utc).isoformat()
    return {"ticket_id": ticket_id, "status": rec["status"], "attribution_stored": True}


@app.get("/api/v1/tickets/{ticket_id}")
def get_ticket(
    ticket_id: str,
    x_api_key: Optional[str] = Header(default=None),
    x_sahyog_timestamp: Optional[str] = Header(default=None),
    x_sahyog_signature: Optional[str] = Header(default=None),
):
    _verify_auth(b"", x_api_key, x_sahyog_timestamp, x_sahyog_signature)
    rec = TICKETS.get(ticket_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Ticket not found.")
    return rec


@app.get("/api/v1/tickets")
def list_tickets():
    return {"tickets": list(TICKETS.values()), "environment": "SANDBOX_CONTRACT_SERVER"}


class SimulateReportWallet(BaseModel):
    wallet_address: str
    network: str = "ethereum"
    complaint_reference: Optional[str] = None
    fraud_category: str = "Investment / Crypto Task Fraud"
    reported_loss_inr: Optional[str] = "₹3,50,000"
    prefer_live_blockchain: bool = True


@app.post("/api/v1/sandbox/dispatch-wallet-webhook")
async def dispatch_wallet_webhook(body: SimulateReportWallet):
    """Fires a REAL HMAC-signed inbound webhook into TRACECHAIN (:8000) to trigger automated PS 26182 attribution."""
    ticket_id = f"SHG-INC-{uuid.uuid4().hex[:8].upper()}"
    event = {
        "event": "wallet_reported",
        "sahyog_ticket_id": ticket_id,
        "complaint_reference": body.complaint_reference or f"NCRP-SBX-{uuid.uuid4().hex[:6].upper()}",
        "wallet_address": body.wallet_address.strip(),
        "network": body.network.strip().lower(),
        "fraud_category": body.fraud_category,
        "reported_loss_inr": body.reported_loss_inr,
        "prefer_live_blockchain": body.prefer_live_blockchain,
        "dispatched_at": datetime.now(timezone.utc).isoformat(),
    }
    raw = json.dumps(event, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    sig = hmac.new(
        TRACECHAIN_WEBHOOK_SECRET.encode("utf-8"),
        ts.encode("utf-8") + b"." + raw,
        hashlib.sha256,
    ).hexdigest()

    TICKETS[ticket_id] = {
        "ticket_id": ticket_id,
        "status": "DISPATCHED_TO_TRACECHAIN",
        "reported_event": event,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    async with httpx.AsyncClient(timeout=35.0) as client:
        resp = await client.post(
            TRACECHAIN_WEBHOOK_URL,
            content=raw,
            headers={
                "Content-Type": "application/json",
                "X-SAHYOG-Timestamp": ts,
                "X-SAHYOG-Signature": sig,
            },
        )
    if resp.status_code != 200:
        TICKETS[ticket_id]["status"] = "WEBHOOK_FAILED"
        TICKETS[ticket_id]["error"] = resp.text[:300]
        raise HTTPException(status_code=502, detail=f"TRACECHAIN webhook returned HTTP {resp.status_code}: {resp.text[:300]}")

    result = resp.json()
    TICKETS[ticket_id]["tracechain_response"] = result
    return {"sahyog_ticket_id": ticket_id, "ticket": TICKETS[ticket_id]}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8100)
