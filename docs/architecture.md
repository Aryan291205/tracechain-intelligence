# TRACECHAIN INTELLIGENCE — System Architecture

TRACECHAIN INTELLIGENCE is a modular-monolith cybercrime investigation and multi-chain blockchain forensics platform uniting **PS 26183** (Identification of Fraud-Linked Cryptocurrency Exchanges) and **PS 26182** (Automated Attribution of Unknown Wallets to Nearest VASPs).

## Core Architectural Separation

The platform enforces a strict separation between three distinct epistemic layers:

1. **Blockchain Facts** — Public ledger records retrieved via chain-specific adapters with full provenance (`source`, `provider`, `retrieved_at`, `block_number`, `transaction_hash`, `adapter_version`, `raw_data_reference`).
2. **Analytical Intelligence** — Algorithmic inferences (graph paths, VASP attribution evidence, cross-chain correlation, ML anomaly scores, cross-complaint links, RAG citations).
3. **Investigative Conclusions** — Human-in-the-loop determinations made by authorized officers after reviewing evidence. No legal action, notice submission, or account ownership assertion is automated.

## High-Level Diagram

```mermaid
flowchart TD
    UI["React + TypeScript UI (Vite + Tailwind + Cytoscape.js + Recharts)"]
    NGINX["Nginx Reverse Proxy (TLS, Rate Limiting, Security Headers)"]
    AUTH["Security Layer (Keycloak OIDC / Argon2id + JWT + TOTP MFA + RBAC/ABAC)"]
    API["FastAPI Modular Monolith (/api/v1/*)"]

    subgraph Engines["Domain Engines"]
        BL["Multi-Chain Blockchain Adapters (ETH, TRON, BTC, BSC, Polygon, Solana)"]
        GR["Graph Engine (NetworkX + Neo4j Sync)"]
        VASP["VASP Attribution Engine (Evidence-Backed)"]
        XC["Cross-Chain Bridge Correlation"]
        CC["Cross-Complaint Correlation (ABAC-Scoped)"]
        ML["ML Engine (Isolation Forest + Feature Explainability)"]
        NLP["Complaint Document Intelligence (PDF/DOCX/TXT + Checksum Validation)"]
        RAG["RAG & Grounded Investigation Assistant"]
        EV["Evidence Vault (SHA-256 + AES-256-GCM + Ed25519 + Hash-Chained Audit)"]
        INT["Government Portal Connectors (NCRP, SAHYOG, Samanvaya)"]
        RPT["PDF Report Generator (ReportLab)"]
    end

    DB[("PostgreSQL + pgvector (or SQLite Local Dev)")]
    OBJ[("MinIO / Encrypted Local Evidence Store")]
    REDIS[("Redis + Celery (or In-Process Background Runner)")]

    UI --> NGINX --> API
    AUTH --> API
    API --> Engines
    Engines --> DB
    EV --> OBJ
    API --> REDIS
```

## Epistemic & Provenance Labels

Every major data record explicitly carries its provenance label so live data and demo data are never mixed silently:

- `LIVE_BLOCKCHAIN`: Retrieved directly from a configured blockchain node/API.
- `PUBLIC_INTELLIGENCE`: Derived from documented public attribution datasets.
- `INVESTIGATOR_VERIFIED`: Reviewed and confirmed by an authorized officer.
- `DEMO_DATA`: Deterministic demonstration dataset for offline/hackathon operation.
- `UNVERIFIED_INFERENCE`: Algorithmic output pending human analyst review.

## Government Portal Boundaries

- **NCRP**: Authorized cybercrime complaint ingestion interface (simulated in `DEMO_MODE` without official API credentials).
- **SAHYOG**: Specifically scoped to **Section 79(3)(b) IT Act notice coordination** to IT intermediaries. It is **not** modeled as a general complaint database or wallet-tracing API. Draft notice packages require explicit authorized officer approval before any submission.
- **Samanvaya**: Extensible interface reserved for authorized interstate LEA intelligence sharing.
