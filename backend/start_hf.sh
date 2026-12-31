#!/usr/bin/env bash
set -euo pipefail

export PORT="${PORT:-7860}"
export TRACECHAIN_WEBHOOK_URL="http://127.0.0.1:${PORT}/api/v1/integrations/sahyog/webhook/report-wallet"

mkdir -p /app/data/evidence_store /app/data/keys /app/data/models

# Launch standalone SAHYOG Sandbox Gateway internally on 127.0.0.1:8100
python sahyog_sandbox_server.py &
SANDBOX_PID=$!

cleanup() {
  kill "${SANDBOX_PID}" 2>/dev/null || true
}
trap cleanup EXIT

# Launch main FastAPI backend on Hugging Face Space port (default 7860)
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}" --proxy-headers --forwarded-allow-ips="*"
