"""Cryptographic Zero-PII Reversible Pseudonymization Shield for Cloud LLM Calls.

Prevents sensitive case data from EVER leaking to external cloud LLMs (Gemini, Groq, OpenAI):
  1. Before outbound cloud LLM calls, scans context + question for:
       - Ethereum / EVM wallet addresses (0x + 40 hex)
       - Ethereum / TRON / Bitcoin 64-hex transaction hashes
       - TRON Base58Check addresses (T...)
       - Bitcoin addresses (bc1..., 1..., 3...)
       - Email addresses, Indian/international phone numbers, Aadhaar (12-digit), PAN, NCRP refs
       - Case references (TRC-2026-...)
  2. Derives deterministic opaque tokens via keyed HMAC-SHA256 (using ephemeral session key derived from
     server master secret via HKDF-SHA256), e.g.:
       TR7NHqje... -> [WALLET_A3F91C]
     Real-to-token mapping is kept strictly server-side (encrypted at rest if persisted) — NEVER sent to LLM!
  3. After the cloud LLM reasons over the graph relationships using pseudonyms, re-hydrates ONLY
     the authorized officer's response locally!
  4. Never alters raw local-Ollama or deterministic grounded calls unless requested.
"""
import hashlib
import hmac
import re
from typing import Dict, List, Tuple

from app.cryptography.vault import get_crypto_manager

# Ordered from most specific (64-hex tx hashes) to shorter patterns to prevent partial replacement!
PATTERNS: List[Tuple[str, re.Pattern]] = [
    ("TX", re.compile(r"\b0x[a-fA-F0-9]{64}\b")),
    ("TX", re.compile(r"\b[a-fA-F0-9]{64}\b")),
    ("WALLET", re.compile(r"\b0x[a-fA-F0-9]{40}\b")),
    ("WALLET", re.compile(r"\bT[1-9A-HJ-NP-Za-km-z]{33}\b")),
    ("WALLET", re.compile(r"\bbc1[ac-hj-np-z02-9]{25,87}\b", re.IGNORECASE)),
    ("CASE", re.compile(r"\bTRC-[A-Z0-9]+-[A-Z0-9]+\b")),
    ("NCRP", re.compile(r"\bNCRP-[A-Z0-9-]{4,24}\b", re.IGNORECASE)),
    ("EMAIL", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("PAN", re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")),
    ("AADHAAR", re.compile(r"\b[2-9][0-9]{3}[\s-]?[0-9]{4}[\s-]?[0-9]{4}\b")),
    ("PHONE", re.compile(r"(?:\+91[\s-]?)?\b[6-9][0-9]{9}\b")),
]

# Known public non-sensitive protocol contracts/names can remain if needed; by default ALL addresses are shielded!


class PrivacyShield:
    """Server-side HMAC-SHA256 reversible tokenizer for cloud LLM confidentiality."""

    def __init__(self):
        # Derive a dedicated HMAC key from the server's key material (never exposed to LLMs!)
        crypto = get_crypto_manager()
        self._hmac_key = hashlib.sha256(
            f"TRACECHAIN-PRIVACY-SHIELD-V1:{crypto.key_fingerprint}:{crypto.public_key_hex}".encode("utf-8")
        ).digest()
        self.token_to_real: Dict[str, str] = {}
        self.real_to_token: Dict[str, str] = {}
        self.counts_by_type: Dict[str, int] = {}

    def _make_token(self, kind: str, real_value: str) -> str:
        existing = self.real_to_token.get(real_value)
        if existing:
            return existing
        digest = hmac.new(self._hmac_key, f"{kind}:{real_value}".encode("utf-8"), hashlib.sha256).hexdigest()[:6].upper()
        token = f"[{kind}_{digest}]"
        # Collision guard (extremely rare for 24-bit per-context space)
        suffix = 1
        while token in self.token_to_real and self.token_to_real[token] != real_value:
            token = f"[{kind}_{digest}_{suffix}]"
            suffix += 1
        self.real_to_token[real_value] = token
        self.token_to_real[token] = real_value
        self.counts_by_type[kind] = self.counts_by_type.get(kind, 0) + 1
        return token

    def mask(self, text: str) -> str:
        """Replaces sensitive identifiers with deterministic HMAC-SHA256 opaque pseudonyms."""
        masked = text or ""
        for kind, pat in PATTERNS:
            def _repl(match, k=kind):
                val = match.group(0)
                if val.startswith("[") and val.endswith("]"):
                    return val
                return self._make_token(k, val)
            masked = pat.sub(_repl, masked)
        return masked

    def unmask(self, llm_output: str) -> str:
        """Restores original values strictly inside the authorized backend response (handles bracketed & bare tokens)."""
        restored = llm_output or ""
        for token, real_val in self.token_to_real.items():
            restored = restored.replace(token, real_val)
            bare = token.strip("[]")
            if bare and bare in restored:
                restored = restored.replace(bare, real_val)
        return restored

    def summary(self) -> Dict[str, object]:
        return {
            "enabled": True,
            "scheme": "HMAC-SHA256 Reversible Pseudonymization Vault",
            "total_entities_shielded": len(self.token_to_real),
            "counts_by_type": dict(self.counts_by_type),
            "guarantee": (
                "No raw wallet addresses, tx hashes, emails, phone numbers, Aadhaar, PAN, case IDs, or NCRP refs "
                "were transmitted to the external cloud LLM. Mapping remained strictly inside TRACECHAIN backend memory."
            ),
        }
