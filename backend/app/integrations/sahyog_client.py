"""Production-grade HMAC-SHA256 authenticated HTTP client for the SAHYOG API Gateway.

Supports two endpoints identically via configuration (zero code changes):
  1. Local standalone SAHYOG Sandbox Server (SAHYOG_MODE=sandbox, http://127.0.0.1:8100)
  2. Official MHA / I4C SAHYOG API once onboarded (SAHYOG_MODE=live, official base URL + creds)

Never scrapes restricted portals and never claims live government connectivity in sandbox mode.
"""
import asyncio
import hashlib
import hmac
import json
import time
import uuid
from typing import Any, Dict, Optional

import httpx

from app.core.config import get_settings


def compute_hmac_signature(secret: str, timestamp: str, body_bytes: bytes) -> str:
    """Computes HMAC-SHA256 over '<timestamp>.<raw_body>' to prevent replay and tampering."""
    msg = timestamp.encode("utf-8") + b"." + body_bytes
    return hmac.new(secret.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def verify_hmac_signature(secret: str, timestamp: str, body_bytes: bytes, signature: str, max_skew_seconds: int = 300) -> bool:
    if not secret or not timestamp or not signature:
        return False
    try:
        ts_val = int(timestamp)
    except ValueError:
        return False
    if abs(int(time.time()) - ts_val) > max_skew_seconds:
        return False
    expected = compute_hmac_signature(secret, timestamp, body_bytes)
    return hmac.compare_digest(expected, signature.strip().lower())


class SahyogAPIClient:
    def __init__(self):
        self.settings = get_settings()
        self.base_url = self.settings.SAHYOG_API_BASE.rstrip("/")
        self.api_key = self.settings.SAHYOG_API_KEY
        self.hmac_secret = self.settings.SAHYOG_HMAC_SECRET
        self.mode = self.settings.SAHYOG_MODE.lower()

    def _signed_headers(self, body_bytes: bytes, idempotency_key: Optional[str] = None) -> Dict[str, str]:
        ts = str(int(time.time()))
        sig = compute_hmac_signature(self.hmac_secret, ts, body_bytes)
        return {
            "Content-Type": "application/json",
            "X-API-Key": self.api_key,
            "X-SAHYOG-Timestamp": ts,
            "X-SAHYOG-Signature": sig,
            "X-Idempotency-Key": idempotency_key or uuid.uuid4().hex,
            "User-Agent": "TRACECHAIN-Intelligence-SAHYOG-Client/1.0",
        }

    async def check_gateway_health(self) -> Dict[str, Any]:
        if not self.base_url:
            return {"reachable": False, "status": "CONFIGURATION REQUIRED", "mode": self.mode}
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                r = await client.get(f"{self.base_url}/api/v1/health")
                if r.status_code == 200:
                    data = r.json()
                    return {
                        "reachable": True,
                        "status": "CONNECTED" if self.mode == "live" else "LIVE HTTP SANDBOX",
                        "gateway_service": data.get("service", "sahyog-gateway"),
                        "gateway_url": self.base_url,
                        "mode": self.mode,
                    }
                return {"reachable": False, "status": "UNAVAILABLE", "http_status": r.status_code}
        except Exception as exc:
            return {"reachable": False, "status": "UNAVAILABLE", "error": str(exc), "gateway_url": self.base_url}

    async def submit_approved_disclosure_request(self, payload: Dict[str, Any], idempotency_key: str) -> Dict[str, Any]:
        """Dispatches an officer-approved lawful disclosure/freezing request package over signed HTTP."""
        body_bytes = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        headers = self._signed_headers(body_bytes, idempotency_key=idempotency_key)
        last_err = ""
        for attempt in range(3):
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        f"{self.base_url}/api/v1/disclosure-requests",
                        content=body_bytes,
                        headers=headers,
                    )
                    if resp.status_code in (200, 201):
                        return {"ok": True, "http_status": resp.status_code, "data": resp.json()}
                    if resp.status_code >= 500:
                        last_err = f"HTTP {resp.status_code}: {resp.text[:200]}"
                        await asyncio.sleep(0.5 * (2 ** attempt))
                        continue
                    return {"ok": False, "http_status": resp.status_code, "error": resp.text[:300]}
            except Exception as exc:
                last_err = str(exc)
                await asyncio.sleep(0.4 * (attempt + 1))
        return {"ok": False, "http_status": 0, "error": last_err or "SAHYOG Gateway unreachable"}

    async def push_attribution_callback(self, sahyog_ticket_id: str, attribution_payload: Dict[str, Any]) -> Dict[str, Any]:
        """Pushes automated PS 26182 nearest-VASP attribution results back to SAHYOG over signed HTTP."""
        body_bytes = json.dumps(attribution_payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
        headers = self._signed_headers(body_bytes, idempotency_key=f"attr-{sahyog_ticket_id}")
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(
                    f"{self.base_url}/api/v1/tickets/{sahyog_ticket_id}/attribution",
                    content=body_bytes,
                    headers=headers,
                )
                return {
                    "ok": resp.status_code in (200, 201),
                    "http_status": resp.status_code,
                    "data": resp.json() if resp.status_code in (200, 201) else None,
                    "error": None if resp.status_code in (200, 201) else resp.text[:250],
                }
        except Exception as exc:
            return {"ok": False, "http_status": 0, "error": str(exc)}

    async def fetch_ticket_status(self, sahyog_ticket_id: str) -> Dict[str, Any]:
        headers = self._signed_headers(b"")
        try:
            async with httpx.AsyncClient(timeout=6.0) as client:
                resp = await client.get(
                    f"{self.base_url}/api/v1/tickets/{sahyog_ticket_id}",
                    headers=headers,
                )
                if resp.status_code == 200:
                    return {"ok": True, "data": resp.json()}
                return {"ok": False, "http_status": resp.status_code, "error": resp.text[:200]}
        except Exception as exc:
            return {"ok": False, "error": str(exc)}
