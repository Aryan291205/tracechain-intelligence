# TRACECHAIN INTELLIGENCE

**Tagline:** *From Suspicious Wallet to Financial Crime Intelligence.*

**TRACECHAIN INTELLIGENCE** is a full-stack, security-first **multi-chain blockchain forensics, cryptocurrency fraud attribution, and cybercrime investigation platform** designed for **MHA / I4C Problem Statements PS 26182** (*Automated Attribution of Unknown Cryptocurrency Wallets to Nearest VASPs*) and **PS 26183** (*Real-Time Identification of Fraud-Linked Cryptocurrency Exchanges from Victim-Reported Suspect Wallets*).

> **Core Epistemic Rule:** The platform strictly separates **Blockchain Facts** (public ledger records with provenance), **Analytical Intelligence** (graph paths, attribution evidence, ML/GNN risk indicators, RAG citations), and **Investigative Conclusions** (human-in-the-loop officer decisions). It never auto-submits legal notices or claims wallet ownership from on-chain connectivity alone.

---

## Key Capabilities

| Module | Current Implementation |
| --- | --- |
| **Backend API (`backend/app`)** | Modular-monolith **FastAPI** + **Pydantic v2** + **SQLAlchemy 2.0** + **Alembic baseline** (`0001_initial_schema.py`). Runs zero-setup on **SQLite** locally or **PostgreSQL 16 + pgvector** in Docker. |
| **Frontend UI (`frontend/src`)** | **React + TypeScript + Vite + Tailwind CSS + TanStack Query + Cytoscape.js + Recharts** (`:5180`). Clean institutional login portal, **7 consolidated tabbed workspaces** with URL-synced tabs (`Overview`, `Investigations`, `Tracing`, `Attribution`, `Assistant`, `Evidence & Reports`, `System`), auto-detected wallet networks, per-asset breakdowns, and officer-friendly views. |
| **Multi-Chain Engine** | Live adapters for **Ethereum Mainnet**, **Ethereum Sepolia Testnet** (MetaMask demo ready), **Polygon** (`Etherscan V2` + `Blockscout V2` fallback), **TRON** (`TronGrid V1` with API key for `TRX` + `TRC-20 USDT`), **Bitcoin** (`Mempool.space` read-only UTXO API), and **Solana** (read-only JSON-RPC balance + signature refs). **BSC** address validation is ready (history requires a paid Etherscan tier). |
| **Graph & Live Multi-Hop Crawler** | **NetworkX** (with optional idempotent **Neo4j** `MERGE` sync via `/api/v1/graph/sync-neo4j`) supporting BFS/DFS, Dijkstra shortest paths, Connected Components, Louvain communities, PageRank, fan-out/consolidation typology detection, and a bounded **recursive live crawler** (`/api/v1/tracing/live-crawl`) that stops automatically at labeled exchanges, bridges, mixers, and freezable token contracts. |
| **VASP Attribution Engine** | Evidence-backed registry (`VERIFIED`, `STRONGLY_SUPPORTED`, `PROBABLE`, `UNKNOWN` — no invented random `%` scores) pre-seeded with **13 public mainnet labels** (`PUBLIC_INTELLIGENCE`: Binance, Coinbase, Tether USDT, Circle USDC, Stargate, Across, Wormhole, Polygon PoS Bridge, Uniswap V3, Tornado Cash) plus clearly tagged sample entries. |
| **Live Cross-Chain Bridge Correlation** | Keyless public protocol verification via **LayerZero Scan** (Stargate / omnichain) and **Wormholescan** (Wormhole VAAs) (`POST /api/v1/cross-chain/correlate-live`). Marks `CONFIRMED` **only** when a verifiable protocol message ID (`GUID` / VAA ID) and destination settlement transaction both exist. |
| **Cross-Complaint Correlation** | Discovers shared wallets, transactions, and intermediaries across cases with **ABAC redaction** and officer confirmation workflow. |
| **AI / ML & Deep Learning (`backend/app/ml`)** | Trained on **real public datasets** (no synthetic supervised labels) with **exact native TreeSHAP** explanations: **Ethereum XGBoost + PyTorch Residual MLP ensemble** (`ROC-AUC 0.9970`, `F1 0.9508`), **Elliptic++ Bitcoin Actor XGBoost** (`ROC-AUC 0.8164` on 114,345 unseen wallets), **2-layer sparse PyTorch GraphSAGE GNN** (`Elliptic++` ensemble `F1 0.7763`), and **Isolation Forest**. Scores prioritize officer review only. |
| **Complaint Intake & Offline OCR** | Magic-byte + extension validated uploads (`.pdf`, `.docx`, `.txt`, `.png`, `.jpg`, `.jpeg`), **100% offline on-device OCR** (`rapidocr-onnxruntime` / **PaddleOCR ONNX** + `pypdfium2` for scanned PDFs), regex + **cryptographic checksum validation**, editable wallet networks, and direct case creation. |
| **Hybrid RAG & Zero-PII PrivacyShield** | Case-adaptive dynamic prompt builder (**6 output modes** + fraud playbooks), **ABAC-first hybrid retrieval** (word `(1,2)` + char `(3,5)` n-gram TF-IDF + case/mode query expansion + optional `sentence-transformers` backend), automatic **Gemini (`gemini-3-flash-preview`) → Groq (`openai/gpt-oss-120b`) → local grounded** failover, prompt-injection stripping, and **PrivacyShield** (HMAC-SHA256 pseudonymization masking wallets, tx hashes, case IDs, NCRP refs, emails, phone, PAN, and Aadhaar *before* outbound cloud LLM calls). |
| **Cryptography & Tamper-Evident Vault** | **Argon2id**, **JWT** + rotating SHA-256 refresh tokens, **TOTP MFA** (encrypted at rest), **Keycloak OIDC** mode, **RBAC + ABAC** case isolation, **SHA-256** hashing, **AES-256-GCM** encrypted storage (local or real **MinIO S3**), **X25519 ECDH → HKDF-SHA256** envelopes, **Ed25519** manifest signatures, **Merkle root**, **HashiCorp Vault KV v2** client, and an **append-only hash-chained `AuditEvent` ledger** with live tamper verification. |
| **Signed PDF Reports** | **ReportLab** PDF generator built strictly from database records, automatically encrypted, hashed, Ed25519-signed, and vaulted. |
| **Government Portal Integrations** | Bidirectional **HMAC-SHA256** signed HTTP **SAHYOG** client + inbound auto-attribution webhook + standalone **SAHYOG API Gateway Sandbox** (`:8100`). Draft notice packages (`Sec. 79(3)(b)` IT Act) require human officer approval. **NCRP** & **Samanvaya** are clean authorized connector boundaries (never scrape restricted portals). |
| **Background Jobs & Observability** | **Celery** task module (`backend/app/background/celery_app.py`), **Prometheus `/metrics`**, **Grafana** dashboard provisioning, **Nginx TLS 1.3** config, **Wazuh** rule template, and GitHub Actions CI. |

---

## Quick Start (Local Mode — No Docker Required)

### Option A: One Command (Recommended)
```powershell
.\start_local.ps1
```
Starts all three local services:
- **Web UI:** `http://localhost:5180`
- **FastAPI Backend & Swagger Docs:** `http://127.0.0.1:8000` (`/docs`)
- **SAHYOG API Gateway Sandbox:** `http://127.0.0.1:8100`

### Option B: Manual Start
```powershell
# Backend
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000

# Frontend (separate terminal)
cd frontend
npm run dev
```

### Local Development Accounts (`DEMO_MODE=true` only)

| UI Role Label | Email | Password | Access Scope |
| --- | --- | --- | --- |
| **Senior Officer** | `priya.sharma@i4c.gov.in.demo` | `TraceChain@2026!` | Full case oversight, approvals, audit log |
| **Investigator** | `arjun.mehta@i4c.gov.in.demo` | `TraceChain@2026!` | Assigned cases only (ABAC enforced) |
| **Administrator** | `admin@tracechain.local` | `AdminTrace@2026!` | System config, officer management, audit log |

*(Additional seeded backend RBAC test profiles include Forensic Analyst `kavya.nair@i4c.gov.in.demo` and Auditor `rohan.verma@audit.gov.in.demo`.)*

---

## Production Docker Compose Stack
```bash
cp .env.example .env
# Update secrets, API keys, and set DEMO_MODE=false for production
docker compose up --build -d
```
Includes **PostgreSQL 16 + pgvector**, **Neo4j 5**, **Redis 7**, **Celery worker**, **MinIO**, **Keycloak 26**, **HashiCorp Vault**, **Prometheus**, **Grafana**, **SAHYOG Sandbox**, **FastAPI**, **React**, and **Nginx**.

---

## Environment Variables (`.env`)
Copy `.env.example` to `.env` (never commit `.env`):
- `ETHERSCAN_API_KEY` — live Ethereum mainnet, Sepolia testnet & Polygon history (Blockscout V2 fallback works without a key)
- `TRONGRID_API_KEY` — authenticated TRON / TRC-20 USDT history (free tier at https://www.trongrid.io)
- `GEMINI_API_KEY` / `GEMINI_MODEL` — primary cloud LLM behind PrivacyShield
- `GROQ_API_KEY` / `GROQ_MODEL` — automatic failover backup LLM
- `SOLANA_RPC_URL` — optional Helius/Shyft endpoint for expanded Solana tracing
- `AUTH_MODE=keycloak`, `STORAGE_BACKEND=minio`, `NEO4J_ENABLED=true`, `VAULT_ENABLED=true` — production toggles
- `NCRP_API_BASE` / `SAHYOG_API_BASE` / `SAMANVAYA_API_BASE` — official MHA/I4C credentials required for live government connectivity

---

## Verification, Security & Diagnostics

```powershell
# Read-only environment check (does not print secrets)
.\backend\.venv\Scripts\python.exe scripts\verify_environment.py

# Backend test suite (16/16 passing)
cd backend
.\.venv\Scripts\pytest.exe -q

# Bandit static security scan (0 medium/high issues)
.\.venv\Scripts\bandit.exe -r app -ll

# Frontend typecheck & production build
cd ..\frontend
npm run build
```

---

## Documentation
- [docs/architecture.md](docs/architecture.md) — system & module architecture
- [docs/database_schema.md](docs/database_schema.md) — relational & graph entities
- [docs/api_documentation.md](docs/api_documentation.md) — REST API reference
- [docs/blockchain_adapters.md](docs/blockchain_adapters.md) — multi-chain adapters & limitations
- [docs/ml_evaluation_report.md](docs/ml_evaluation_report.md) — Kaggle Ethereum & Elliptic++ ML/DL/GNN benchmarks
- [docs/security.md](docs/security.md) — authentication, cryptography, PrivacyShield & hardening checklist
- [docs/setup_guide.md](docs/setup_guide.md) — local & Docker setup instructions

---

## Honest Boundaries & Pre-Production Notes
- **Official Gov Portals (`NCRP`, `SAHYOG`, `Samanvaya`):** Have no public APIs and require formal MHA/I4C authorization. Production connectivity uses official endpoints via `.env` — never scraping.
- **VASP Attribution & ML:** Exchange deposit wallets do **not** identify customers, and ML/GNN scores do **not** prove guilt; lawful disclosure and freezing always require human officer approval.
- **API Keys:** Rotate any development API keys before public or government deployment.
