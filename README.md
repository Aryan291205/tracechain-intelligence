# TRACECHAIN INTELLIGENCE

**Tagline:** *From Suspicious Wallet to Financial Crime Intelligence.*

TRACECHAIN INTELLIGENCE is a full-stack, security-first **multi-chain blockchain forensics, cryptocurrency fraud attribution, and cybercrime investigation platform** designed around **PS 26183** (*Identification of Fraud-Linked Cryptocurrency Exchanges*) and **PS 26182** (*Automated Attribution of Unknown Wallets to Nearest VASPs*) for MHA / I4C cybercrime workflows.

> **Core Epistemic Rule:** The platform strictly separates **Blockchain Facts** (public ledger records with provenance), **Analytical Intelligence** (graph paths, attribution evidence, experimental ML indicators, RAG citations), and **Investigative Conclusions** (human-in-the-loop officer determinations).

---

## Key Capabilities Implemented

| Module | Real Implementation |
|---|---|
| **Backend API (`backend/app`)** | Modular-monolith **FastAPI** + **Pydantic v2** + **SQLAlchemy 2.0** (PostgreSQL+pgvector in Docker, SQLite zero-setup locally) |
| **Cybersecurity & Auth** | **Argon2id** password hashing, **JWT** access tokens + rotating hashed refresh tokens, **TOTP MFA** (`pyotp`), **Keycloak OIDC** mode, **RBAC** (5 roles) + **ABAC** case-level assignment enforcement on every endpoint, security headers & strict CORS |
| **Cryptographic Evidence Vault** | **SHA-256** hashing, **AES-256-GCM** authenticated encryption at rest (unique 96-bit nonce per file), **Ed25519** digital signatures over canonical JSON manifests, **Merkle root** batch integrity, and a **hash-chained append-only AuditEvent ledger** with tamper verification |
| **Multi-Chain Blockchain Engine** | Abstract adapter registry + normalizer supporting **Ethereum** (EIP-55 Keccak checksum, Blockscout V2 + Etherscan V2 + JSON-RPC/ERC-20 logs), **TRON** (Base58Check double-SHA256, TronGrid API for TRX + TRC-20 USDT), **Bitcoin** (Bech32/Base58Check, Mempool.space read-only UTXO API), plus **BSC**, **Polygon**, and **Solana** boundaries |
| **Graph & Fund-Flow Engine** | **NetworkX** (with optional **Neo4j** sync) supporting BFS/DFS multi-hop tracing, Dijkstra shortest paths to VASPs, Connected Components, Louvain communities, PageRank, fan-out/consolidation typology detection, rendered via **Cytoscape.js** |
| **VASP Attribution Engine** | Evidence-backed registry (`VERIFIED`, `STRONGLY_SUPPORTED`, `PROBABLE`, `UNKNOWN` — no invented random confidence %) with revision history, supporting tx references, and mandatory legal limitations |
| **Cross-Chain Intelligence** | Protocol-specific bridge correlation (`CONFIRMED`, `PROBABLE`, `UNRESOLVED`) distinguishing relayer/pool mechanics from naive amount matching |
| **Cross-Complaint Correlation** | Shared wallet/tx/intermediary discovery across cases with **strict ABAC redaction** (unassigned target case titles remain `[RESTRICTED]`) and human review workflow |
| **Explainable ML Engine** | **scikit-learn Isolation Forest** anomaly scoring over 8 graph/temporal features with baseline z-score contributions — explicitly marked **experimental** |
| **Complaint NLP & RAG** | Magic-byte + extension upload security, PDF/DOCX/TXT extraction, regex + **cryptographic checksum validation** (no LLM address validation), source passage spans, **ABAC-scoped TF-IDF RAG** with prompt-injection neutralization + optional OpenAI/Gemini/Ollama LLM hook |
| **PDF Forensic Reports** | **ReportLab** PDF generator built strictly from live DB records, automatically encrypted, hashed, Ed25519-signed, and vaulted |
| **Gov Portal Boundaries** | Clearly labeled **NCRP** (simulated demo intake), **SAHYOG** (strictly scoped to **Section 79(3)(b) IT Act** draft notice packages requiring human officer approval — never auto-submits!), and **Samanvaya** boundary |

---

## Quick Start (Zero-Docker Local Mode)

### 1. Start the Backend
```powershell
cd "e:\My Projects\MIT Hackathon\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
- API Docs (Swagger): `http://localhost:8000/docs`
- Automatically creates DB schema & seeds clearly labeled `DEMO_DATA` on first launch.

### 2. Start the Frontend
```powershell
cd "e:\My Projects\MIT Hackathon\frontend"
npm run dev
```
- UI: `http://localhost:5173`

### Local Development Demo Accounts (`DEMO_MODE=true` only)
| Role | Email | Password |
|---|---|---|
| Senior Investigator (Full Access) | `priya.sharma@i4c.gov.in.demo` | `TraceChain@2026!` |
| Investigator (ABAC Restricted — cannot open INV002) | `arjun.mehta@i4c.gov.in.demo` | `TraceChain@2026!` |
| Forensic Analyst | `kavya.nair@i4c.gov.in.demo` | `TraceChain@2026!` |
| Read-Only Auditor | `rohan.verma@audit.gov.in.demo` | `TraceChain@2026!` |
| System Administrator | `admin@tracechain.local` | `AdminTrace@2026!` |

---

## Production-Style Docker Compose Stack
```bash
cp .env.example .env
# Edit .env with strong secrets
docker compose up --build -d
```
Launches **PostgreSQL 16 + pgvector**, **Neo4j 5**, **Redis 7**, **Celery worker**, **MinIO**, **Keycloak 26**, **FastAPI**, **React**, and **Nginx**.

---

## Manual Connections & Optional API Keys (`.env`)
- `ETHERSCAN_API_KEY` — higher-rate Ethereum/ERC-20 history (free tier at etherscan.io; Blockscout V2 works out of the box without a key)
- `TRONGRID_API_KEY` — higher TRON/TRC-20 limits (free tier at trongrid.io; anonymous tier works out of the box)
- `LLM_PROVIDER=openai` + `LLM_API_KEY` — enable hosted LLM synthesis on top of grounded RAG retrieval
- `KEYCLOAK_ISSUER_URL` + `AUTH_MODE=keycloak` — switch to enterprise OIDC/Keycloak authentication
- `NCRP_API_BASE` / `SAHYOG_API_BASE` / `SAMANVAYA_API_BASE` — requires **official MHA/I4C authorization and API specifications** (never scrape restricted government portals)

---

## Testing & Verification
```powershell
# Backend Pytest suite (validators, crypto, RBAC/ABAC, RAG isolation, graph, VASP, PDF, tamper detection)
& ".\backend\.venv\Scripts\pytest.exe" ".\backend\tests\test_tracechain.py" -v

# Bandit security static analysis
& ".\backend\.venv\Scripts\bandit.exe" -r ".\backend\app" -ll

# Frontend production build
cd frontend; npm run build
```

See [docs/](docs/) for full architecture, database schema, security, blockchain adapters, and setup documentation.
