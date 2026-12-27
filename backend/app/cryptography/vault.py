import base64
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


def canonical_json_bytes(payload: Dict[str, Any]) -> bytes:
    """Deterministic canonical serialization before hashing or signing."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_text(text: str) -> str:
    return sha256_bytes(text.encode("utf-8"))


def compute_merkle_root(hashes: List[str]) -> str:
    """Computes SHA-256 Merkle root over an ordered list of hex digests."""
    if not hashes:
        return sha256_bytes(b"TRACECHAIN_EMPTY_MERKLE_TREE")
    level = list(hashes)
    while len(level) > 1:
        next_level = []
        for i in range(0, len(level), 2):
            left = level[i]
            right = level[i + 1] if i + 1 < len(level) else left
            combined = sha256_text(f"{left}:{right}")
            next_level.append(combined)
        level = next_level
    return level[0]


class CryptoKeyManager:
    """Loads AES-256-GCM and Ed25519 keys from HashiCorp Vault, env vars, or dev-local gitignored keyfiles."""

    @staticmethod
    def _load_from_hashicorp_vault(settings) -> Dict[str, str]:
        import httpx
        mount = settings.VAULT_MOUNT_PATH.strip("/")
        parts = mount.split("/", 1)
        kv_path = f"{parts[0]}/data/{parts[1]}" if len(parts) == 2 else f"secret/data/{mount}"
        url = f"{settings.VAULT_ADDR.rstrip('/')}/v1/{kv_path}"
        resp = httpx.get(url, headers={"X-Vault-Token": settings.VAULT_TOKEN}, timeout=5.0)
        resp.raise_for_status()
        return (resp.json().get("data") or {}).get("data") or {}

    def __init__(self):
        settings = get_settings()
        keys_dir = Path(settings.KEYS_PATH)
        keys_dir.mkdir(parents=True, exist_ok=True)
        self.key_source = "dev_local_keyfile"

        aes_hex = settings.EVIDENCE_AES_KEY_HEX
        ed_seed_hex = settings.SIGNING_ED25519_SEED_HEX

        if settings.VAULT_ENABLED and settings.VAULT_ADDR and settings.VAULT_TOKEN:
            try:
                secrets = self._load_from_hashicorp_vault(settings)
                aes_hex = secrets.get("evidence_aes_key_hex", aes_hex)
                ed_seed_hex = secrets.get("signing_ed25519_seed_hex", ed_seed_hex)
                self.key_source = "hashicorp_vault"
            except Exception as exc:
                raise RuntimeError(f"HashiCorp Vault key retrieval failed: {exc}") from exc

        # AES-256-GCM master key (32 bytes)
        if aes_hex:
            self._aes_key = bytes.fromhex(aes_hex)
            if self.key_source != "hashicorp_vault":
                self.key_source = "env_secret"
        else:
            aes_file = keys_dir / "evidence_aes256.key"
            if aes_file.exists():
                self._aes_key = aes_file.read_bytes()
            else:
                self._aes_key = os.urandom(32)
                aes_file.write_bytes(self._aes_key)
                try:
                    os.chmod(aes_file, 0o600)
                except OSError:
                    pass

        if len(self._aes_key) != 32:
            raise ValueError("AES-256-GCM key must be exactly 32 bytes.")

        # Ed25519 signing keypair
        if ed_seed_hex:
            seed = bytes.fromhex(ed_seed_hex)
            self._ed_private = Ed25519PrivateKey.from_private_bytes(seed)
            if self.key_source != "hashicorp_vault":
                self.key_source = "env_secret"
        else:
            pem_file = keys_dir / "evidence_ed25519.pem"
            if pem_file.exists():
                self._ed_private = serialization.load_pem_private_key(pem_file.read_bytes(), password=None)
            else:
                self._ed_private = Ed25519PrivateKey.generate()
                pem_bytes = self._ed_private.private_bytes(
                    encoding=serialization.Encoding.PEM,
                    format=serialization.PrivateFormat.PKCS8,
                    encryption_algorithm=serialization.NoEncryption(),
                )
                pem_file.write_bytes(pem_bytes)
                try:
                    os.chmod(pem_file, 0o600)
                except OSError:
                    pass

        self._ed_public: Ed25519PublicKey = self._ed_private.public_key()
        raw_pub = self._ed_public.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.public_key_hex = raw_pub.hex()
        self.key_fingerprint = sha256_bytes(raw_pub)[:16].upper()

    def encrypt_bytes(self, plaintext: bytes, associated_data: bytes = b"") -> Tuple[bytes, Dict[str, str]]:
        """Encrypts bytes with AES-256-GCM using a unique 96-bit nonce."""
        nonce = os.urandom(12)
        aesgcm = AESGCM(self._aes_key)
        ciphertext = aesgcm.encrypt(nonce, plaintext, associated_data or None)
        metadata = {
            "algorithm": "AES-256-GCM",
            "nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "key_source": self.key_source,
        }
        return ciphertext, metadata

    def decrypt_bytes(self, ciphertext: bytes, metadata: Dict[str, str], associated_data: bytes = b"") -> bytes:
        nonce = base64.b64decode(metadata["nonce_b64"])
        aesgcm = AESGCM(self._aes_key)
        try:
            return aesgcm.decrypt(nonce, ciphertext, associated_data or None)
        except InvalidTag as exc:
            raise ValueError("AES-256-GCM authentication tag verification failed (possible tampering).") from exc

    def sign_manifest(self, manifest: Dict[str, Any]) -> str:
        """Returns base64-encoded Ed25519 signature over canonical JSON bytes."""
        sig = self._ed_private.sign(canonical_json_bytes(manifest))
        return base64.b64encode(sig).decode("ascii")

    def verify_manifest(self, manifest: Dict[str, Any], signature_b64: str) -> bool:
        try:
            sig = base64.b64decode(signature_b64)
            self._ed_public.verify(sig, canonical_json_bytes(manifest))
            return True
        except (InvalidSignature, ValueError, TypeError):
            return False


@lru_cache
def get_crypto_manager() -> CryptoKeyManager:
    return CryptoKeyManager()
