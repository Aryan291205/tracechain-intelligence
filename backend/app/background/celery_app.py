"""Celery application and background task definitions for TRACECHAIN INTELLIGENCE.

Matches the Docker Compose worker command:
    celery -A app.background.celery_app.celery_app worker --loglevel=info --concurrency=2

In local environments without Celery/Redis installed, importing this module remains safe
and exposes ``CELERY_AVAILABLE = False`` without crashing the API server.
"""
import asyncio
import logging
from typing import Any, Dict, Optional

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()

try:
    from celery import Celery  # type: ignore

    celery_app = Celery(
        "tracechain",
        broker=settings.CELERY_BROKER_URL,
        backend=settings.CELERY_RESULT_BACKEND,
    )
    celery_app.conf.update(
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        task_track_started=True,
        task_acks_late=True,
        worker_prefetch_multiplier=1,
        broker_connection_retry_on_startup=True,
    )
    CELERY_AVAILABLE = True
except ImportError:
    celery_app = None
    CELERY_AVAILABLE = False


def _task(name: str):
    if CELERY_AVAILABLE and celery_app is not None:
        return celery_app.task(name=name, bind=True, max_retries=2, default_retry_delay=10)

    def _decorator(fn):
        return fn

    return _decorator


@_task("tracechain.live_wallet_crawl")
def task_live_wallet_crawl(
    self_or_addr,
    start_address: Optional[str] = None,
    network: str = "ethereum",
    case_id: Optional[int] = None,
    max_depth: int = 2,
    max_wallets: int = 8,
    job_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Runs bounded multi-hop live blockchain crawl as a background worker job."""
    from app.background.jobs import update_job_record
    from app.core.database import SessionLocal
    from app.graph_engine.live_tracer import run_recursive_live_crawl

    addr = start_address if CELERY_AVAILABLE else self_or_addr
    db = SessionLocal()
    try:
        if job_id:
            update_job_record(db, job_id, "RUNNING", 15, f"Crawling {network} graph from {addr[:10]}...")
        result = asyncio.run(
            run_recursive_live_crawl(
                db=db,
                start_address=addr,
                network=network,
                case_id=case_id,
                max_depth=max_depth,
                max_wallets=max_wallets,
            )
        )
        if job_id:
            update_job_record(db, job_id, "COMPLETED", 100, "Multi-hop live crawl completed.", result_data=result)
        return result
    except Exception as exc:
        logger.exception("Live crawl job failed: %s", exc)
        if job_id:
            update_job_record(db, job_id, "FAILED", 100, f"Crawl failed: {exc}", error_detail=str(exc))
        raise
    finally:
        db.close()


@_task("tracechain.verify_audit_chain")
def task_verify_audit_chain(_self=None, job_id: Optional[str] = None) -> Dict[str, Any]:
    """Verifies hash-chain continuity across the append-only AuditEvent ledger."""
    from app.background.jobs import update_job_record
    from app.core.database import SessionLocal
    from app.evidence.audit import verify_audit_chain

    db = SessionLocal()
    try:
        result = verify_audit_chain(db)
        if job_id:
            update_job_record(db, job_id, "COMPLETED", 100, f"Audit chain check: {result['status']}", result_data=result)
        return result
    except Exception as exc:
        if job_id:
            update_job_record(db, job_id, "FAILED", 100, f"Verification failed: {exc}", error_detail=str(exc))
        raise
    finally:
        db.close()


@_task("tracechain.sync_neo4j")
def task_sync_neo4j(_self=None, job_id: Optional[str] = None) -> Dict[str, Any]:
    """Synchronizes normalized PostgreSQL transactions and VASP labels into Neo4j."""
    from app.background.jobs import update_job_record
    from app.core.database import SessionLocal
    from app.graph_engine.neo4j_sync import sync_transactions_to_neo4j

    db = SessionLocal()
    try:
        result = sync_transactions_to_neo4j(db)
        if job_id:
            status = "COMPLETED" if result.get("synced") else "FAILED"
            update_job_record(db, job_id, status, 100, result.get("message", ""), result_data=result)
        return result
    finally:
        db.close()
