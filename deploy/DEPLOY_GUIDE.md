# Free Cloud Deployment Guide — Hugging Face Spaces + Vercel

This setup deploys **100% of TRACECHAIN INTELLIGENCE for free** with **16 GB RAM** on the backend — keeping **offline PaddleOCR ONNX, XGBoost ML, live multi-chain APIs, LayerZero/Wormhole bridges, Gemini/Groq PrivacyShield RAG, signed PDFs, Sepolia anchor verification, AND the internal SAHYOG HMAC Sandbox** all running live!

> **Security Rule:** Rotate any API keys previously shown in screenshots before entering them into cloud secrets. Never commit `.env` files.

---

## Step 1 — Deploy Backend on Hugging Face Spaces (Free `2 vCPU / 16 GB RAM`)

1. Sign up free at **https://huggingface.co** → click **New Space**.
2. Configure:
   - **Space name:** `tracechain-api`
   - **SDK:** **`Docker`** (Blank)
   - **Hardware:** **`CPU basic (Free)`** — 2 vCPU, 16 GB RAM
   - **Visibility:** Public or Private *(Public gives the cleanest direct HTTPS URL for Vercel; your `.env` secrets stay encrypted inside Space Secrets!)*
3. Copy the contents of **`backend/`** into your Space repository:
   - Rename `Dockerfile.hf` → **`Dockerfile`** inside the HF Space repo!
   - *(Tip: Skip `.venv/`, `data/tracechain.db`, `__pycache__/`, and `.env` — only push the code, `Dockerfile`, `start_hf.sh`, `requirements.txt`, `sahyog_sandbox_server.py`, and `app/`!)*
   - *(Optional: You can also upload `data/models/eth_live_xgb.json` and `data/models/btc_live_xgb.json` into `data/models/` inside the Space so the real trained XGBoost models run live in the cloud too!)*
4. Add a **YAML header** at the top of your HF Space's `README.md`:
   ```yaml
   ---
   title: TRACECHAIN Intelligence API
   emoji: 🛡️
   colorFrom: blue
   colorTo: indigo
   sdk: docker
   app_port: 7860
   ---
   ```
5. Go to **Space Settings → Variables and secrets → New secret** and add:
   | Name | Value |
   | --- | --- |
   | `SECRET_KEY` | Generate a long random 64-hex string |
   | `ETHERSCAN_API_KEY` | Your Etherscan V2 key |
   | `TRONGRID_API_KEY` | Your TronGrid key |
   | `GEMINI_API_KEY` | Your Gemini key *(rotated)* |
   | `GROQ_API_KEY` | Your Groq key *(rotated)* |
   | `SEPOLIA_ANCHOR_CONTRACT` | `0x4c5F9FFB903592F02e3dB2126c784CA5430FB085` |
   | `SAHYOG_API_KEY` | Random secret string |
   | `SAHYOG_HMAC_SECRET` | Random secret string |
   | `SAHYOG_WEBHOOK_SECRET` | Random secret string |
   | `DEMO_MODE` | `true` *(for hackathon demo profiles)* |
   | `CORS_ORIGINS` | `https://YOUR-VERCEL-APP.vercel.app,http://localhost:5180` *(update right after Step 2!)* |
   | `DATABASE_URL` | *(Optional)* Free **Neon.tech** PostgreSQL URL (`postgresql+psycopg://...`) so cases persist permanently across Space restarts! |
6. Wait ~3–4 minutes for the Docker build to finish.
7. Verify your live backend URL:
   - **`https://YOUR-USERNAME-tracechain-api.hf.space/api/v1/health`** → should return `{"status":"ok",...}`!
   - **`https://YOUR-USERNAME-tracechain-api.hf.space/docs`** → interactive Swagger docs!

---

## Step 2 — Deploy Frontend on Vercel (Free)

1. Go to **https://vercel.com** → sign in with GitHub → **Add New → Project**.
2. Import **`Aryan291205/tracechain-intelligence`**.
3. Configure:
   - **Root Directory:** **`frontend`** *(important!)*
   - **Framework Preset:** `Vite` (auto-detected)
   - **Build Command:** `npm run build`
   - **Output Directory:** `dist`
4. Add **Environment Variable**:
   - **Key:** `VITE_API_BASE_URL`
   - **Value:** `https://YOUR-USERNAME-tracechain-api.hf.space/api/v1`
   *(No trailing slash!)*
5. Click **Deploy** → wait ~45 seconds → copy your live **`https://YOUR-APP.vercel.app`** URL!

---

## Step 3 — Link CORS (1 Final Click!)

1. Go back to your Hugging Face Space → **Settings → Variables and secrets**.
2. Update **`CORS_ORIGINS`** to:
   ```text
   https://YOUR-APP.vercel.app,http://localhost:5180
   ```
3. The Space restarts automatically in ~15 seconds.

---

## Step 4 — Verify Your Live Public App!

Open **`https://YOUR-APP.vercel.app`** and test:
- Login (`Senior Officer`)
- Refreshing `/investigations?tab=cases` or `/system?tab=security` (no 404 thanks to `vercel.json`!)
- Live **TRON / Ethereum / Sepolia / Bitcoin** wallet analysis
- Live **LayerZero** cross-chain lookup
- Live **SAHYOG** HMAC auto-trace roundtrip (runs internally inside the HF container!)
- **System → Security & Log → Check On-Chain** (verifies your live Sepolia `TraceChainAnchor` contract!)

> **Quick Tip:** Use **Neon.tech** (free serverless PostgreSQL) for `DATABASE_URL` if you want created cases & audit logs to survive Space sleep/restarts — otherwise SQLite automatically re-seeds the clean demo dataset on restart.
