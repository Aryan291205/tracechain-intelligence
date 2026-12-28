# TRACECHAIN INTELLIGENCE — Security Architecture

This document summarizes the implemented security controls, cryptographic protections, access boundaries, and remaining deployment-hardening requirements.

---

## 1. Authentication & Session Security

- **Password Hashing:** `Argon2id` (`time_cost=2`, `memory_cost=65536`, `parallelism=2`) via `argon2-cffi`.
- **JWT Sessions:** Short-lived access tokens (`JWT_ACCESS_EXPIRE_MINUTES=30`) with unique `jti`, paired with rotating SHA-256-hashed refresh tokens stored in `refresh_tokens`.
- **Multi-Factor Authentication (MFA):** TOTP via `pyotp`. User `mfa_secret` values are **encrypted at rest** using AES-256-GCM (`enc:v1:...`).
- **Keycloak OIDC Mode:** Supported when `AUTH_MODE=keycloak` using RS256 JWKS verification against `KEYCLOAK_ISSUER_URL` (`infrastructure/keycloak/tracechain-realm.json`).

---

## 2. Authorization (RBAC + ABAC)

- **Server-side RBAC** enforced on every sensitive endpoint in `backend/app/core/permissions.py` (never relying on UI button hiding).
- **Case-Level ABAC Isolation:** Investigators can only read, upload to, or analyze cases they own or are assigned to (`assert_case_access` / `get_accessible_case_ids`). Cross-complaint links redact restricted metadata from unauthorized cases.
- **User Administration:** `POST /api/v1/users` and `PATCH /api/v1/users/{id}` are restricted strictly to `system_admin` and recorded in the audit ledger.

---

## 3. Cryptography & Tamper-Evident Evidence Vault

Implemented in `backend/app/cryptography/vault.py`, `backend/app/evidence/storage.py`, and `backend/app/evidence/audit.py`:

| Control | Algorithm / Standard | Purpose |
| --- | --- | --- |
| Integrity Hashing | `SHA-256` | Files, evidence manifests, reports, audit chain |
| Storage Encryption | `AES-256-GCM` (unique nonce + AAD) | All stored complaints, evidence files, MFA secrets |
| Asymmetric Key Exchange | `X25519` ECDH → `HKDF-SHA256` → `AES-256-GCM` | Sealed cryptographic envelopes (`/security/envelope/*`) |
| Digital Signatures | `Ed25519` (canonical JSON) | Evidence manifests, reports, envelope signatures |
| Batch Integrity | `SHA-256` Merkle Root | Case evidence inventory verification |
| Audit Ledger | Hash-chained append-only `AuditEvent` | Detects deleted, modified, or reordered records |
| Key Management | HashiCorp Vault KV v2 client (`VAULT_ENABLED=true`) | Centralized production secrets & key rotation |

---

## 4. Upload, API & LLM Security

- **File Uploads:** Extension allowlist (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`, `.json`), size limit (`MAX_UPLOAD_SIZE_MB`), magic-byte signature validation, sanitized UUID storage paths, and traversal checks on both local storage and MinIO S3.
- **SAHYOG Webhook Security:** Bidirectional `HMAC-SHA256` request signing (`X-TraceChain-Signature`) verified with constant-time comparison (`hmac.compare_digest`).
- **RAG & LLM PrivacyShield (`backend/app/rag/privacy_shield.py`):** Reversible HMAC-SHA256 pseudonymization masks wallet addresses, transaction hashes, case IDs, NCRP references, emails, PAN, Aadhaar, and phone numbers **before** outbound cloud LLM calls and re-hydrates locally.
- **Prompt-Injection Defense:** Known instruction-override patterns are stripped from untrusted document chunks prior to indexing and LLM prompt assembly.
- **Reverse Proxy:** TLS 1.3 and security header template in `infrastructure/nginx/nginx-tls.conf`.

---

## 5. Pre-Deployment Hardening Checklist

Before any public or government deployment:

1. **Rotate API Keys:** Replace any Etherscan, Gemini, Groq, or SAHYOG keys used during development.
2. **Disable `DEMO_MODE`:** Set `DEMO_MODE=false`, generate a 64-hex `SECRET_KEY`, and configure `AUTH_MODE=keycloak`.
3. **Enable External Secret Manager:** Set `VAULT_ENABLED=true` and store AES-256-GCM / Ed25519 / X25519 keys outside the application container.
4. **Enable TLS 1.3 & Postgres:** Run behind `nginx-tls.conf`, switch `DATABASE_URL` to PostgreSQL + `pgvector`, and run `alembic upgrade head`.
5. **Run Static & Container Scans:** Execute `bandit -r app -ll`, Semgrep, and Trivy in CI before release.
6. **Log Retention:** Evaluate rolling log-retention compliance (e.g., CERT-In directions) for production hosting.
