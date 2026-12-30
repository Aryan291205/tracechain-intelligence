from functools import lru_cache
from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "TRACECHAIN INTELLIGENCE"
    APP_ENV: str = "development"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = True
    SECRET_KEY: str = "dev-only-insecure-change-me-use-64-hex-chars-in-production-0001"
    API_V1_PREFIX: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5180,http://127.0.0.1:5180,http://localhost:5173,http://127.0.0.1:5173,http://localhost:80"
    DEMO_MODE: bool = True
    ENABLE_LIVE_BLOCKCHAIN_APIS: bool = True

    # Database
    DATABASE_URL: str = "sqlite:///./data/tracechain.db"

    # Neo4j (optional)
    NEO4J_ENABLED: bool = False
    NEO4J_URI: str = "bolt://localhost:7687"
    NEO4J_USER: str = "neo4j"
    NEO4J_PASSWORD: str = ""

    # Redis & Celery (optional)
    REDIS_ENABLED: bool = False
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # Object storage
    STORAGE_BACKEND: str = "local"  # local | minio
    LOCAL_STORAGE_PATH: str = "./data/evidence_store"
    KEYS_PATH: str = "./data/keys"
    MINIO_ENDPOINT: str = "localhost:9000"
    MINIO_ACCESS_KEY: str = ""
    MINIO_SECRET_KEY: str = ""
    MINIO_BUCKET: str = "tracechain-evidence"
    MINIO_SECURE: bool = False

    # Vault & Crypto
    VAULT_ENABLED: bool = False
    VAULT_ADDR: str = "http://localhost:8200"
    VAULT_TOKEN: str = ""
    VAULT_MOUNT_PATH: str = "secret/tracechain"
    EVIDENCE_AES_KEY_HEX: str = ""
    SIGNING_ED25519_SEED_HEX: str = ""

    # Auth
    AUTH_MODE: str = "local"  # local | keycloak
    KEYCLOAK_ISSUER_URL: str = "http://localhost:8080/realms/tracechain"
    KEYCLOAK_CLIENT_ID: str = "tracechain-web"
    KEYCLOAK_AUDIENCE: str = "tracechain-api"
    JWT_ACCESS_EXPIRE_MINUTES: int = 30
    JWT_REFRESH_EXPIRE_DAYS: int = 7
    JWT_ALGORITHM: str = "HS256"
    MFA_ISSUER_NAME: str = "TRACECHAIN INTELLIGENCE"

    # Blockchain providers
    ETHEREUM_RPC_URL: str = "https://ethereum-rpc.publicnode.com"
    SEPOLIA_RPC_URL: str = "https://ethereum-sepolia-rpc.publicnode.com"
    SEPOLIA_ANCHOR_CONTRACT: str = "0x4c5F9FFB903592F02e3dB2126c784CA5430FB085"
    ETHERSCAN_API_KEY: str = ""
    ETHERSCAN_API_BASE: str = "https://api.etherscan.io/v2/api"
    BLOCKSCOUT_ETH_API: str = "https://eth.blockscout.com/api/v2"
    TRONGRID_API_BASE: str = "https://api.trongrid.io"
    TRONGRID_API_KEY: str = ""
    BITCOIN_API_BASE: str = "https://mempool.space/api"
    BSC_RPC_URL: str = "https://bsc-rpc.publicnode.com"
    POLYGON_RPC_URL: str = "https://polygon-bor-rpc.publicnode.com"
    SOLANA_RPC_URL: str = "https://api.mainnet-beta.solana.com"
    BLOCKCHAIN_HTTP_TIMEOUT: int = 15
    BLOCKCHAIN_MAX_RETRIES: int = 2

    # Upload limits
    MAX_UPLOAD_SIZE_MB: int = 15

    # LLM & RAG
    LLM_PROVIDER: str = "auto"  # auto (gemini->groq->local) | local_grounded | gemini | groq | openai | ollama
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"
    LLM_BASE_URL: str = ""
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3-flash-preview"
    GROQ_API_KEY: str = ""
    GROQ_MODEL: str = "openai/gpt-oss-120b"
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    RAG_EMBEDDING_BACKEND: str = "tfidf"
    SENTENCE_TRANSFORMER_MODEL: str = "all-MiniLM-L6-v2"

    # Government portal integrations
    NCRP_MODE: str = "demo"
    NCRP_API_BASE: str = ""
    NCRP_API_KEY: str = ""
    SAHYOG_MODE: str = "sandbox"  # sandbox | live | demo
    SAHYOG_API_BASE: str = "http://127.0.0.1:8100"
    SAHYOG_API_KEY: str = "tc-sahyog-sandbox-key-2026"
    SAHYOG_HMAC_SECRET: str = "tc-sahyog-sandbox-hmac-secret-change-in-prod"
    SAHYOG_WEBHOOK_SECRET: str = "tc-sahyog-inbound-webhook-secret-change-in-prod"
    SAMANVAYA_MODE: str = "demo"
    SAMANVAYA_API_BASE: str = ""
    SAMANVAYA_API_KEY: str = ""

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    def ensure_local_dirs(self) -> None:
        if self.DATABASE_URL.startswith("sqlite:///"):
            db_path = self.DATABASE_URL.replace("sqlite:///", "", 1)
            Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        Path(self.LOCAL_STORAGE_PATH).mkdir(parents=True, exist_ok=True)
        Path(self.KEYS_PATH).mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_local_dirs()
    return settings
