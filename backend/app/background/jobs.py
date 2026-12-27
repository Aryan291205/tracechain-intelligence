import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy.orm import Session
from app.models.entities import BackgroundJob


def create_job_record(db: Session, job_type: str, user_id: Optional[int], case_id: Optional[int] = None, message: str = "Queued") -> BackgroundJob:
    job = BackgroundJob(
        job_id=f"JOB-{uuid.uuid4().hex[:10].upper()}",
        job_type=job_type,
        case_id=case_id,
        status="QUEUED",
        progress=0,
        message=message,
        created_by=user_id,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def update_job_record(
    db: Session,
    job_id: str,
    status: str,
    progress: int,
    message: str,
    result_data: Optional[Dict[str, Any]] = None,
    error_detail: Optional[str] = None,
):
    job = db.query(BackgroundJob).filter(BackgroundJob.job_id == job_id).first()
    if not job:
        return
    job.status = status
    job.progress = progress
    job.message = message
    if result_data is not None:
        job.result_data = result_data
    if error_detail is not None:
        job.error_detail = error_detail
    job.updated_at = datetime.now(timezone.utc)
    db.commit()
