# Security & Cryptography Architecture

TRACECHAIN follows OWASP Top 10 / ASVS and Zero Trust design principles.

## 1. Identity & Access Management
- **Dual-Mode Auth**: Supports **Keycloak OIDC/JWT** (`AUTH_MODE=keycloak`) and **local Argon2id + JWT** (`AUTH_MODE=local`) with rotating refresh tokens and revocation.
- **MFA (TOTP RFC 6238)**: Built-in enrollment/verification via `pyotp` with authenticator-app provisioning URI.
- **RBAC Roles**: `system_admin`, `senior_investigator`, `investigator`, `forensic_analyst`, `auditor`.
- **ABAC Case-Level Authorization**: Every case-scoped endpoint enforces both role AND case assignment checks server-side. Cross-complaint correlation only reveals redacted link metadata for unassigned target cases — never target complaint text or victim PII.

## 2. Cryptographic Evidence Protection
- **SHA-256**: Computed over exact raw bytes of uploaded complaints, evidence files, graph snapshots, canonical manifests, and generated PDF reports.
- **AES-256-GCM**: Authenticated encryption at rest with a unique random 96-bit nonce per stored object. Master keys load from HashiCorp Vault / environment (`EVIDENCE_AES_KEY_HEX`) or an auto-generated gitignored dev keyfile in local mode.
- **Ed25519 Digital Signatures**: Canonical sorted-key JSON evidence manifests and audit checkpoints are signed with Ed25519. Any mutation invalidates verification.
- **Hash-Chained Append-Only Audit Ledger**: Every `AuditEvent` links `previous_hash` → SHA-256(`sequence | timestamp | actor | action | case_id | event_data | previous_hash`) → `current_hash` + Ed25519 signature.
- **Merkle Tree Verification**: Batch evidence integrity computes a SHA-256 Merkle root across a case's evidence items.

> **Important limitation**: A local hash chain alone cannot defeat a privileged host administrator who controls both the DB and signing key. In production, signing keys must reside in HashiCorp Vault / HSM with externalized signed checkpoints.

## 3. File Upload & Input Security
- Strict extension allowlist (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`).
- Magic-byte header verification matching declared file type.
- Max file size enforcement (15 MB default).
- Filename sanitization and UUID-based storage keys preventing path traversal.
- Prompt-injection guardrails on RAG ingestion and query handling (system instructions cannot be overridden by retrieved document text).
- Security headers enforced at both Nginx and FastAPI middleware (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`, strict CORS).

## 4. Audit & Compliance Notes
- No passwords, bearer tokens, private keys, or API keys are ever written to logs or returned in API responses.
- For Indian deployments, configure log retention and incident reporting procedures per applicable CERT-In directions (e.g. rolling 180-day log retention in Indian jurisdiction).
