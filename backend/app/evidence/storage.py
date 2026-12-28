import io
import os
import re
import uuid
from pathlib import Path
from typing import Dict, Tuple

from app.core.config import get_settings
from app.cryptography.vault import get_crypto_manager, sha256_bytes

SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]")
ALLOWED_EXTENSIONS = {".pdf", ".docx", ".txt", ".png", ".jpg", ".jpeg", ".json"}
MAGIC_PREFIXES = {
    ".pdf": (b"%PDF",),
    ".png": (b"\x89PNG\r\n\x1a\n",),
    ".jpg": (b"\xff\xd8\xff",),
    ".jpeg": (b"\xff\xd8\xff",),
    ".docx": (b"PK\x03\x04",),
}


def sanitize_filename(filename: str) -> str:
    base = os.path.basename(filename or "upload.bin")
    cleaned = SAFE_FILENAME_RE.sub("_", base)
    return cleaned[:180] or "upload.bin"


def validate_upload(filename: str, data: bytes) -> Tuple[str, str]:
    """Validates extension, size, and magic bytes. Returns (safe_name, extension)."""
    settings = get_settings()
    max_bytes = settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024
    if not data:
        raise ValueError("Uploaded file is empty.")
    if len(data) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_MB} MB.")

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError(f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_EXTENSIONS)}")

    expected = MAGIC_PREFIXES.get(ext)
    if expected and not any(data.startswith(sig) for sig in expected):
        raise ValueError(f"File content does not match expected magic bytes for '{ext}'.")

    return safe_name, ext


def _get_minio_client():
    """Creates a MinIO S3 client using environment-configured credentials."""
    from minio import Minio  # type: ignore

    settings = get_settings()
    client = Minio(
        settings.MINIO_ENDPOINT,
        access_key=settings.MINIO_ACCESS_KEY,
        secret_key=settings.MINIO_SECRET_KEY,
        secure=settings.MINIO_SECURE,
    )
    if not client.bucket_exists(settings.MINIO_BUCKET):
        client.make_bucket(settings.MINIO_BUCKET)
    return client, settings.MINIO_BUCKET


def store_encrypted_object(data: bytes, category: str, extension: str = ".bin") -> Dict[str, object]:
    """Encrypts bytes with AES-256-GCM and stores them in MinIO (when configured) or local encrypted store."""
    settings = get_settings()
    crypto = get_crypto_manager()
    file_hash = sha256_bytes(data)
    safe_category = SAFE_FILENAME_RE.sub("_", category).strip("._") or "evidence"
    safe_ext = extension if extension.startswith(".") else f".{extension}"
    object_id = f"{safe_category}/{uuid.uuid4().hex}{safe_ext}.enc"
    aad = f"tracechain:{object_id}".encode("utf-8")
    ciphertext, enc_meta = crypto.encrypt_bytes(data, associated_data=aad)
    enc_meta["aad"] = aad.decode("utf-8")

    if settings.STORAGE_BACKEND == "minio":
        client, bucket = _get_minio_client()
        client.put_object(
            bucket,
            object_id,
            io.BytesIO(ciphertext),
            length=len(ciphertext),
            content_type="application/octet-stream",
        )
        backend_used = "minio"
    else:
        root = Path(settings.LOCAL_STORAGE_PATH).resolve()
        target = (root / object_id).resolve()
        if not str(target).startswith(str(root)):
            raise ValueError("Path traversal attempt detected.")
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(ciphertext)
        backend_used = "local_encrypted"

    return {
        "storage_backend": backend_used,
        "file_reference": object_id,
        "sha256_hash": file_hash,
        "size_bytes": len(data),
        "encryption_metadata": enc_meta,
    }


def retrieve_decrypted_object(file_reference: str, encryption_metadata: Dict[str, str]) -> bytes:
    """Retrieves and decrypts a stored evidence object from MinIO or local store, rejecting path traversal."""
    settings = get_settings()
    crypto = get_crypto_manager()

    # Reject traversal segments regardless of storage backend
    if not file_reference or ".." in file_reference.split("/") or file_reference.startswith("/"):
        raise ValueError("Invalid object reference (path traversal rejected).")

    if settings.STORAGE_BACKEND == "minio":
        client, bucket = _get_minio_client()
        resp = client.get_object(bucket, file_reference)
        try:
            ciphertext = resp.read()
        finally:
            resp.close()
            resp.release_conn()
    else:
        root = Path(settings.LOCAL_STORAGE_PATH).resolve()
        target = (root / file_reference).resolve()
        if not str(target).startswith(str(root)):
            raise ValueError("Invalid object reference (path traversal rejected).")
        if not target.exists():
            raise FileNotFoundError(f"Evidence object missing from storage: {file_reference}")
        ciphertext = target.read_bytes()

    aad = encryption_metadata.get("aad", "").encode("utf-8")
    return crypto.decrypt_bytes(ciphertext, encryption_metadata, associated_data=aad)
