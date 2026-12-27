# Setup & Manual Integration Guide

## Option A — Local Zero-Docker Run (Recommended for Immediate Testing)

### 1. Backend
```powershell
cd "e:\My Projects\MIT Hackathon\backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```
Open interactive OpenAPI docs at `http://localhost:8000/docs`.

### 2. Frontend
```powershell
cd "e:\My Projects\MIT Hackathon\frontend"
npm install
npm run dev
```
Open `http://localhost:5173`.

### Default Local Development Accounts (Seeded in `DEMO_MODE=true`)
| Role | Email | Password |
|---|---|---|
| Senior Investigator | `priya.sharma@i4c.gov.in.demo` | `TraceChain@2026!` |
| Investigator | `arjun.mehta@i4c.gov.in.demo` | `TraceChain@2026!` |
| Forensic Analyst | `kavya.nair@i4c.gov.in.demo` | `TraceChain@2026!` |
| Read-Only Auditor | `rohan.verma@audit.gov.in.demo` | `TraceChain@2026!` |
| System Administrator | `admin@tracechain.local` | `AdminTrace@2026!` |

> Note: These accounts exist **only** in local development `DEMO_MODE`. Change/remove them and switch to Keycloak before any real deployment.

## Option B — Full Production-Style Docker Stack
Install Docker Desktop, copy `.env.example` to `.env`, set strong secrets, and run:
```bash
docker compose up --build -d
```
This launches PostgreSQL + pgvector, Neo4j, Redis, Celery worker, MinIO, Keycloak, FastAPI, React, and Nginx.

## Manual Connections You Can Optionally Configure in `.env`
- `ETHERSCAN_API_KEY` — higher-reliability Ethereum history
- `ETHEREUM_RPC_URL` — Alchemy/Infura/QuickNode endpoint
- `TRONGRID_API_KEY` — higher TRON TRC-20 query limits
- `LLM_PROVIDER` + `LLM_API_KEY` — connect OpenAI / Gemini / Ollama for enhanced RAG synthesis (otherwise runs deterministic evidence-grounded synthesis)
- `NCRP_API_BASE` / `SAHYOG_API_BASE` / `SAMANVAYA_API_BASE` — requires **official government authorization and credentials**; never scrape restricted portals.
