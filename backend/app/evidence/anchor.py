"""Read-only Ethereum Sepolia checkpoint anchor verification.

Verifies whether a SHA-256 audit chain head_hash or evidence Merkle root
has been immutably anchored in the deployed TraceChainAnchor smart contract.
No private key is required or stored — all calls are strictly read-only.
"""
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from web3 import Web3

from app.core.config import get_settings

ANCHOR_ABI = [
    {"inputs": [], "name": "authority", "outputs": [{"type": "address"}], "stateMutability": "view", "type": "function"},
    {"inputs": [], "name": "count", "outputs": [{"type": "uint256"}], "stateMutability": "view", "type": "function"},
    {
        "inputs": [{"name": "rootHash", "type": "bytes32"}],
        "name": "verifyHash",
        "outputs": [{"name": "exists", "type": "bool"}, {"name": "anchoredAt", "type": "uint256"}],
        "stateMutability": "view",
        "type": "function",
    },
]


def _normalize_bytes32(hex_hash: str) -> bytes:
    cleaned = (hex_hash or "").strip().lower()
    if cleaned.startswith("0x"):
        cleaned = cleaned[2:]
    if len(cleaned) != 64:
        raise ValueError("Hash must be exactly 64 hex characters (32-byte SHA-256 digest).")
    return bytes.fromhex(cleaned)


def check_onchain_anchor(hash_to_check: Optional[str] = None) -> Dict[str, Any]:
    """Reads TraceChainAnchor state from Ethereum Sepolia and verifies optional root hash."""
    settings = get_settings()
    contract_addr = (settings.SEPOLIA_ANCHOR_CONTRACT or "").strip()
    if not contract_addr:
        return {"configured": False, "status": "NOT_CONFIGURED", "message": "SEPOLIA_ANCHOR_CONTRACT is not set."}

    explorer_url = f"https://sepolia.etherscan.io/address/{contract_addr}"
    try:
        w3 = Web3(Web3.HTTPProvider(settings.SEPOLIA_RPC_URL, request_kwargs={"timeout": 12}))
        checksum_addr = Web3.to_checksum_address(contract_addr)
        contract = w3.eth.contract(address=checksum_addr, abi=ANCHOR_ABI)

        authority = contract.functions.authority().call()
        total_checkpoints = int(contract.functions.count().call())

        result: Dict[str, Any] = {
            "configured": True,
            "network": "sepolia",
            "chain_id": 11155111,
            "contract_address": checksum_addr,
            "explorer_url": explorer_url,
            "authority": authority,
            "total_checkpoints": total_checkpoints,
            "checked_hash": None,
            "anchored": False,
            "anchored_at": None,
            "status": "CONNECTED",
            "privacy_note": "Only 32-byte SHA-256 root hashes are stored on-chain — zero victim or case PII.",
        }

        if hash_to_check:
            raw32 = _normalize_bytes32(hash_to_check)
            exists, ts = contract.functions.verifyHash(raw32).call()
            result["checked_hash"] = "0x" + raw32.hex()
            result["anchored"] = bool(exists)
            result["anchored_at"] = (
                datetime.fromtimestamp(int(ts), tz=timezone.utc).isoformat() if exists and int(ts) > 0 else None
            )
            result["status"] = "ANCHORED ON-CHAIN" if exists else "NOT YET ANCHORED"

        return result
    except Exception as exc:
        return {
            "configured": True,
            "network": "sepolia",
            "contract_address": contract_addr,
            "explorer_url": explorer_url,
            "status": "UNAVAILABLE",
            "anchored": False,
            "error": str(exc),
        }
