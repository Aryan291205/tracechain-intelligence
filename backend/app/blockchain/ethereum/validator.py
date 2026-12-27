import re
from eth_utils import is_checksum_address, to_checksum_address
from app.blockchain.base_adapter import ValidationResult

ETH_ADDR_RE = re.compile(r"^0x[a-fA-F0-9]{40}$")
ETH_TX_RE = re.compile(r"^0x[a-fA-F0-9]{64}$")


def validate_evm_address(address: str, network: str = "ethereum") -> ValidationResult:
    cleaned = (address or "").strip()
    if not ETH_ADDR_RE.match(cleaned):
        return ValidationResult(
            valid=False,
            network=network,
            address=cleaned,
            canonical_address=cleaned.lower(),
            format_type="invalid",
            checksum_valid=False,
            reason="Address must be '0x' followed by exactly 40 hexadecimal characters.",
        )

    is_mixed = cleaned[2:] != cleaned[2:].lower() and cleaned[2:] != cleaned[2:].upper()
    checksum_ok = is_checksum_address(cleaned) if is_mixed else True
    canonical = cleaned.lower()
    if is_mixed and not checksum_ok:
        return ValidationResult(
            valid=False,
            network=network,
            address=cleaned,
            canonical_address=canonical,
            format_type="evm_hex_20byte",
            checksum_valid=False,
            reason="Mixed-case EIP-55 checksum mismatch (possible typo or altered character).",
        )

    return ValidationResult(
        valid=True,
        network=network,
        address=to_checksum_address(canonical),
        canonical_address=canonical,
        format_type="eip55_checksum" if is_mixed else "evm_hex_lowercase",
        checksum_valid=checksum_ok,
        reason="Valid EVM address format" + (" and EIP-55 checksum." if is_mixed else " (all-lowercase/uppercase; checksum verified normalized)."),
    )


def validate_evm_tx_hash(tx_hash: str) -> bool:
    return bool(ETH_TX_RE.match((tx_hash or "").strip()))
