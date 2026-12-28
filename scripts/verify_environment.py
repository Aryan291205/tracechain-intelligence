"""Read-only environment verification script for TRACECHAIN INTELLIGENCE.

Usage:
    python scripts/verify_environment.py
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))


def check_mod(name: str, optional: bool = False) -> str:
    found = importlib.util.find_spec(name) is not None
    if found:
        return "[OK]"
    return "[OPTIONAL-MISSING]" if optional else "[MISSING]"


def main() -> int:
    print("=== TRACECHAIN INTELLIGENCE Environment Check ===")
    print(f"Python: {sys.version.split()[0]}")
    print("\n-- Core Backend Packages --")
    for mod in ("fastapi", "uvicorn", "sqlalchemy", "alembic", "httpx", "web3", "networkx", "cryptography", "argon2", "jwt", "pyotp", "reportlab"):
        print(f"  {check_mod(mod):20s} {mod}")

    print("\n-- ML / DL Packages --")
    for mod in ("numpy", "pandas", "sklearn", "xgboost", "torch"):
        print(f"  {check_mod(mod, optional=(mod == 'torch')):20s} {mod}")

    print("\n-- Optional Production Drivers --")
    for mod in ("psycopg", "pgvector", "neo4j", "redis", "celery", "minio", "prometheus_client"):
        print(f"  {check_mod(mod, optional=True):20s} {mod}")

    print("\n-- Configuration Flags (no secrets printed) --")
    try:
        from app.core.config import get_settings

        s = get_settings()
        print(f"  DATABASE_URL scheme : {s.DATABASE_URL.split('://')[0]}")
        print(f"  DEMO_MODE           : {s.DEMO_MODE}")
        print(f"  AUTH_MODE           : {s.AUTH_MODE}")
        print(f"  STORAGE_BACKEND     : {s.STORAGE_BACKEND}")
        print(f"  NEO4J_ENABLED       : {s.NEO4J_ENABLED}")
        print(f"  VAULT_ENABLED       : {s.VAULT_ENABLED}")
        print(f"  ETHERSCAN_API_KEY   : {'SET' if s.ETHERSCAN_API_KEY else 'NOT SET'}")
        print(f"  GEMINI_API_KEY      : {'SET' if s.GEMINI_API_KEY else 'NOT SET'}")
        print(f"  GROQ_API_KEY        : {'SET' if s.GROQ_API_KEY else 'NOT SET'}")
    except Exception as exc:
        print(f"  [ERROR] Could not load settings: {exc}")
        return 1

    print("\n-- Trained ML Artifacts (data/models/) --")
    models_dir = ROOT / "data" / "models"
    for fname in ("eth_live_xgb.json", "eth_live_mlp.pt", "btc_live_xgb.json", "elliptic_btc_xgb.json"):
        p = models_dir / fname
        print(f"  {'[OK]' if p.exists() else '[NOT PRESENT]':20s} {fname}")

    print("\n-- Frontend Assets --")
    print(f"  {'[OK]' if (ROOT / 'frontend' / 'package.json').exists() else '[MISSING]':20s} frontend/package.json")
    print(f"  {'[OK]' if (ROOT / 'frontend' / 'dist' / 'index.html').exists() else '[NOT BUILT]':20s} frontend/dist/index.html")
    print("\nDone.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
