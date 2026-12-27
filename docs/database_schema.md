# Database Schema

TRACECHAIN uses **SQLAlchemy 2.0** supporting **PostgreSQL 16 + pgvector** in production Docker deployments and **SQLite** for zero-friction local development.

## Core Entities

| Table | Responsibility | Key Constraints / Indexes |
|---|---|---|
| `users` | Application users mapped to Keycloak `sub` or local Argon2id identity, role, TOTP MFA state | Unique `email`, unique `keycloak_subject` |
| `refresh_tokens` | Rotating hashed refresh tokens for session revocation | Unique `token_hash`, FK `user_id` |
| `investigation_cases` | Investigation metadata, status (`NEW`, `UNDER_INVESTIGATION`, `PENDING_REVIEW`, `COMPLETED`, `ARCHIVED`), priority, creator, assigned officer | Unique `case_reference` |
| `case_assignments` | ABAC junction table granting specific officers/analysts/auditors access to cases | Unique `(case_id, user_id)` |
| `case_notes` | Timestamped investigator observations scoped to a case | FK `case_id`, FK `author_id` |
| `complaints` | Complaint intake metadata, external portal ref, extracted JSON, source passage spans, processing status | FK `case_id` (nullable pre-confirmation) |
| `wallets` | Unique canonical blockchain wallets with observed activity metrics & provenance | Unique `(network, canonical_address)` |
| `transactions` | Normalized multi-chain transactions preserving raw native payloads, provider, adapter version & provenance | Unique `(network, transaction_hash, log_index)` |
| `vasps` | Known exchanges, custodial services, bridges & protocols | Unique `name` |
| `vasp_address_labels` | Evidence-backed address labels with source ref, verification status, reviewer & timestamps | Unique `(network, wallet_address)` |
| `attribution_findings` | Case-scoped explainable attribution findings linking wallets, VASPs, supporting tx & limitations | FK `case_id`, FK `wallet_id`, FK `vasp_id` |
| `cross_chain_correlations` | Bridge correlation records (`CONFIRMED`, `PROBABLE`, `UNRESOLVED`) | FK `case_id` |
| `cross_complaint_links` | Discovered relationships across cases requiring human confirmation (`PENDING_REVIEW`, `CONFIRMED`, `DISMISSED`) | Unique `(source_case_id, target_case_id, relationship_type, shared_identifier)` |
| `ml_assessments` | Isolation Forest / anomaly detection scores, model version, feature contributions & limitations | FK `wallet_id`, FK `case_id` |
| `evidence_items` | Stored evidence files, SHA-256 hash, AES-256-GCM nonce/key metadata, Ed25519 signature, verification status | Unique `evidence_ref` |
| `audit_events` | Append-only tamper-evident hash-chained ledger (`sequence`, `previous_hash`, `current_hash`, `signature`) | Unique `sequence`, unique `current_hash` |
| `document_chunks` | RAG chunk text, serialized embedding vector (or `pgvector`), page/section ref, `access_scope` & `case_id` | Indexed `case_id`, `access_scope` |
| `integration_records` | External connector requests/responses (NCRP, SAHYOG, Samanvaya), notice draft metadata, approval status | FK `case_id` (nullable) |
| `reports` | Generated PDF report metadata, SHA-256 hash, Ed25519 signature & storage object key | Unique `report_ref` |
| `background_jobs` | Async task tracking (`QUEUED`, `RUNNING`, `COMPLETED`, `FAILED`), progress %, error log | Unique `job_id` |
