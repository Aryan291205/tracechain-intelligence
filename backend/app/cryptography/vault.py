import base64
import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, List, Tuple

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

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

        # Separate X25519 asymmetric keypair for hybrid public-key envelope encryption (ECDH + HKDF-SHA256 + AES-256-GCM)
        x_pem_file = keys_dir / "envelope_x25519.pem"
        if x_pem_file.exists():
            self._x_private = serialization.load_pem_private_key(x_pem_file.read_bytes(), password=None)
        else:
            self._x_private = X25519PrivateKey.generate()
            x_bytes = self._x_private.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
            x_pem_file.write_bytes(x_bytes)
            try:
                os.chmod(x_pem_file, 0o600)
            except OSError:
                pass
        self._x_public: X25519PublicKey = self._x_private.public_key()
        raw_x_pub = self._x_public.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw,
        )
        self.x25519_public_key_hex = raw_x_pub.hex()
        self.x25519_fingerprint = sha256_bytes(raw_x_pub)[:16].upper()

    def public_key_bundle(self) -> Dict[str, Any]:
        """Returns ONLY public keys & SHA-256 fingerprints — never private keys."""
        return {
            "key_source": self.key_source,
            "hash_algorithm": "SHA-256",
            "symmetric_encryption": "AES-256-GCM",
            "signing_keypair": {
                "algorithm": "Ed25519",
                "public_key_hex": self.public_key_hex,
                "sha256_fingerprint": self.key_fingerprint,
            },
            "encryption_keypair": {
                "algorithm": "X25519 + HKDF-SHA256 + AES-256-GCM",
                "public_key_hex": self.x25519_public_key_hex,
                "sha256_fingerprint": self.x25519_fingerprint,
            },
            "note": "Private keys stay strictly server-side (Vault / protected 0600 keyfile) and are never exposed via API.",
        }

    def seal_for_public_key(self, plaintext: bytes, recipient_pub_hex: str | None = None) -> Dict[str, str]:
        """Hybrid public-key encryption: Ephemeral X25519 ECDH -> HKDF-SHA256 -> AES-256-GCM + Ed25519 signature."""
        target_hex = (recipient_pub_hex or self.x25519_public_key_hex).strip()
        recipient_pub = X25519PublicKey.from_public_bytes(bytes.fromhex(target_hex))
        ephemeral_priv = X25519PrivateKey.generate()
        ephemeral_pub_raw = ephemeral_priv.public_key().public_bytes(
            encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
        )
        shared_secret = ephemeral_priv.exchange(recipient_pub)
        derived_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=b"TRACECHAIN-ENVELOPE-V1",
        ).derive(shared_secret)
        nonce = os.urandom(12)
        aad = b"tracechain:x25519-envelope-v1"
        ciphertext = AESGCM(derived_key).encrypt(nonce, plaintext, aad)
        envelope_core = {
            "scheme": "X25519-HKDF-SHA256-AES-256-GCM",
            "ephemeral_public_key_hex": ephemeral_pub_raw.hex(),
            "recipient_fingerprint": sha256_bytes(bytes.fromhex(target_hex))[:16].upper(),
            "nonce_b64": base64.b64encode(nonce).decode("ascii"),
            "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
            "plaintext_sha256": sha256_bytes(plaintext),
        }
        envelope_core["ed25519_signature_b64"] = self.sign_manifest(envelope_core)
        return envelope_core

    def open_with_private_key(self, envelope: Dict[str, str]) -> Tuple[bytes, bool]:
        """Decrypts an X25519+HKDF-SHA256+AES-256-GCM envelope using the server's X25519 private key."""
        sig_b64 = envelope.get("ed25519_signature_b64", "")
        core = {k: v for k, v in envelope.items() if k != "ed25519_signature_b64"}
        sig_ok = self.verify_manifest(core, sig_b64) if sig_b64 else False

        eph_pub = X25519PublicKey.from_public_bytes(bytes.fromhex(envelope["ephemeral_public_key_hex"]))
        shared_secret = self._x_private.exchange(eph_pub)
        derived_key = HKDF(
            algorithm=hashes.SHA256(),
            length=32,
            salt=None,
            info=b"TRACECHAIN-ENVELOPE-V1",
        ).derive(shared_secret)
        nonce = base64.b64decode(envelope["nonce_b64"])
        ciphertext = base64.b64decode(envelope["ciphertext_b64"])
        try:
            plaintext = AESGCM(derived_key).decrypt(nonce, ciphertext, b"tracechain:x25519-envelope-v1")
        except InvalidTag as exc:
            raise ValueError("Envelope decryption failed: invalid authentication tag or wrong private key.") from exc
        if envelope.get("plaintext_sha256") and sha256_bytes(plaintext) != envelope["plaintext_sha256"]:
            raise ValueError("SHA-256 integrity mismatch after decryption!")
        return plaintext, sig_ok

    def encrypt_field(self, plaintext: str) -> str:
        """Encrypts sensitive DB string fields (e.g., TOTP MFA secrets) with AES-256-GCM."""
        if not plaintext:
            return ""
        ct, meta = self.encrypt_bytes(plaintext.encode("utf-8"), associated_data=b"tracechain:db-field-v1")
        blob = {"n": meta["nonce_b64"], "c": base64.b64encode(ct).decode("ascii")}
        return "enc:v1:" + base64.b64encode(json.dumps(blob).encode("utf-8")).decode("ascii")

    def decrypt_field(self, stored: str) -> str:
        """Decrypts AES-256-GCM DB string field (supports legacy plaintext seamlessly)."""
        if not stored:
            return ""
        if not stored.startswith("enc:v1:"):
            return stored
        blob = json.loads(base64.b64decode(stored[7:]).decode("utf-8"))
        ct = base64.b64decode(blob["c"])
        pt = self.decrypt_bytes(ct, {"nonce_b64": blob["n"]}, associated_data=b"tracechain:db-field-v1")
        return pt.decode("utf-8")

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
