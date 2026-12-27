import time
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.routes import (
    ai_integrations,
    auth,
    cases,
    complaints,
    dashboard_admin,
    evidence_reports,
    graph_vasp,
    wallets,
)
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.exceptions import TraceChainError
from app.core.logging import logger
from app.core.metrics import HTTP_REQUEST_LATENCY, HTTP_REQUESTS_TOTAL, metrics_response
from app.services.seed_demo import seed_demo_data
from app.services.seed_public_intel import seed_public_intelligence

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("Starting %s v%s (demo_mode=%s, auth_mode=%s)", settings.APP_NAME, settings.APP_VERSION, settings.DEMO_MODE, settings.AUTH_MODE)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        added_pub = seed_public_intelligence(db)
        if added_pub:
            logger.info("Loaded %d public mainnet entity labels (PUBLIC_INTELLIGENCE).", added_pub)
        if settings.DEMO_MODE:
            seed_demo_data(db)
            logger.info("Demo dataset verification/seeding complete.")
    finally:
        db.close()
    yield
    logger.info("Shutting down %s", settings.APP_NAME)


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "AI-Powered Multi-Chain Blockchain Forensics, Cryptocurrency Fraud Attribution "
        "and Cybercrime Investigation Platform (PS 26183 & PS 26182)."
    ),
    version=settings.APP_VERSION,
    lifespan=lifespan,
)

# Strict CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


# Security Headers & Prometheus Telemetry Middleware
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    start = time.perf_counter()
    response = await call_next(request)
    elapsed = time.perf_counter() - start
    if request.url.path != "/metrics":
        HTTP_REQUESTS_TOTAL.labels(request.method, request.url.path, str(response.status_code)).inc()
        HTTP_REQUEST_LATENCY.labels(request.method, request.url.path).observe(elapsed)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Cache-Control"] = "no-store" if "/api/v1/auth/" in request.url.path else response.headers.get("Cache-Control", "no-cache")
    return response


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics():
    return metrics_response()


@app.exception_handler(TraceChainError)
async def tracechain_exception_handler(_request: Request, exc: TraceChainError):
    return JSONResponse(status_code=exc.status_code, content={"detail": exc.message, "code": exc.code})


@app.get("/")
def root():
    return {
        "name": settings.APP_NAME,
        "tagline": "From Suspicious Wallet to Financial Crime Intelligence.",
        "docs": "/docs",
        "api_prefix": settings.API_V1_PREFIX,
        "demo_mode": settings.DEMO_MODE,
    }


prefix = settings.API_V1_PREFIX
app.include_router(dashboard_admin.router, prefix=prefix)
app.include_router(auth.router, prefix=prefix)
app.include_router(cases.router, prefix=prefix)
app.include_router(complaints.router, prefix=prefix)
app.include_router(wallets.router, prefix=prefix)
app.include_router(graph_vasp.router, prefix=prefix)
app.include_router(evidence_reports.router, prefix=prefix)
app.include_router(ai_integrations.router, prefix=prefix)
