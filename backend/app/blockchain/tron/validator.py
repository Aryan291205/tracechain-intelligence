import hashlib
import re
import base58
from app.blockchain.base_adapter import ValidationResult

TRON_B58_RE = re.compile(r"^T[1-9A-HJ-NP-Za-km-z]{33}$")
TRON_HEX_RE = re.compile(r"^41[a-fA-F0-9]{40}$")
TRON_TX_RE = re.compile(r"^[a-fA-F0-9]{64}$")


def tron_hex_to_base58(hex_addr: str) -> str:
    cleaned = hex_addr.strip()
    if cleaned.startswith("0x"):
        cleaned = "41" + cleaned[2:]
    raw = bytes.fromhex(cleaned)
    checksum = hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    return base58.b58encode(raw + checksum).decode("ascii")


def validate_tron_address(address: str) -> ValidationResult:
    cleaned = (address or "").strip()
    if TRON_B58_RE.match(cleaned):
        try:
            decoded = base58.b58decode(cleaned)
            if len(decoded) != 25:
                raise ValueError("Decoded length must be 25 bytes.")
            payload, checksum = decoded[:21], decoded[21:]
            calc = hashlib.sha256(hashlib.sha256(payload).digest()).digest()[:4]
            if payload[0] != 0x41:
                return ValidationResult(
                    valid=False, network="tron", address=cleaned, canonical_address=cleaned,
                    format_type="base58", checksum_valid=False,
                    reason="TRON address version byte must be 0x41.",
                )
            if checksum != calc:
                return ValidationResult(
                    valid=False, network="tron", address=cleaned, canonical_address=cleaned,
                    format_type="base58check", checksum_valid=False,
                    reason="TRON Base58Check double-SHA256 checksum failed (possible typo).",
                )
            return ValidationResult(
                valid=True, network="tron", address=cleaned, canonical_address=cleaned,
                format_type="tron_base58check", checksum_valid=True,
                reason="Valid TRON Base58Check address and double-SHA256 checksum.",
            )
        except Exception as exc:
            return ValidationResult(
                valid=False, network="tron", address=cleaned, canonical_address=cleaned,
                format_type="invalid", checksum_valid=False, reason=str(exc),
            )

    if TRON_HEX_RE.match(cleaned):
        b58 = tron_hex_to_base58(cleaned)
        return ValidationResult(
            valid=True, network="tron", address=b58, canonical_address=b58,
            format_type="tron_hex_41", checksum_valid=True,
            reason="Valid TRON 41-prefixed hex address (normalized to Base58Check).",
        )

    return ValidationResult(
        valid=False, network="tron", address=cleaned, canonical_address=cleaned,
        format_type="invalid", checksum_valid=False,
        reason="TRON address must be Base58Check starting with 'T' (34 chars) or 41-prefixed hex.",
    )


def validate_tron_tx_hash(tx_hash: str) -> bool:
    return bool(TRON_TX_RE.match((tx_hash or "").strip()))
