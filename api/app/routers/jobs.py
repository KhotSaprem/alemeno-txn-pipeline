import uuid
from decimal import Decimal
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Job, JobSummary, Transaction
from app.schemas import (
    CategorySpend,
    JobCreateResponse,
    JobListItem,
    JobResultsResponse,
    JobStatusResponse,
    JobSummarySchema,
    TransactionSchema,
)
from app.tasks.pipeline import process_job
from app.utils.storage import save_upload

router = APIRouter()


# ── POST /jobs/upload ──────────────────────────────────────────────────────────

@router.post("/upload", response_model=JobCreateResponse, status_code=202)
async def upload_job(file: UploadFile = File(..., description="CSV file to process"), db: Session = Depends(get_db)):
    file_path = await save_upload(file)
    job = Job(filename=file_path, status="pending")
    db.add(job)
    db.commit()
    db.refresh(job)

    process_job.delay(str(job.id))

    return JobCreateResponse(job_id=job.id)


# ── GET /jobs/{job_id}/status ──────────────────────────────────────────────────

@router.get("/{job_id}/status", response_model=JobStatusResponse)
def get_job_status(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    summary_schema: Optional[JobSummarySchema] = None
    if job.status == "completed" and job.summary:
        summary_schema = JobSummarySchema.model_validate(job.summary)

    return JobStatusResponse(
        job_id=job.id,
        status=job.status,
        filename=job.filename,
        row_count_raw=job.row_count_raw,
        row_count_clean=job.row_count_clean,
        created_at=job.created_at,
        completed_at=job.completed_at,
        error_message=job.error_message,
        summary=summary_schema,
    )


# ── GET /jobs/{job_id}/results ─────────────────────────────────────────────────

@router.get("/{job_id}/results", response_model=JobResultsResponse)
def get_job_results(job_id: uuid.UUID, db: Session = Depends(get_db)):
    job = db.query(Job).filter(Job.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status != "completed":
        raise HTTPException(status_code=409, detail=f"Job is not completed yet (status: {job.status}).")

    transactions = db.query(Transaction).filter(Transaction.job_id == job_id).all()
    anomalies = [t for t in transactions if t.is_anomaly]

    # Per-category spend
    rows = (
        db.query(Transaction.category, func.sum(Transaction.amount).label("total"))
        .filter(Transaction.job_id == job_id)
        .group_by(Transaction.category)
        .all()
    )
    category_breakdown = [
        CategorySpend(category=r.category or "Unknown", total_amount=Decimal(str(r.total or 0)))
        for r in rows
    ]

    narrative = None
    risk_level = None
    if job.summary:
        narrative = job.summary.narrative
        risk_level = job.summary.risk_level

    return JobResultsResponse(
        job_id=job.id,
        transactions=[TransactionSchema.model_validate(t) for t in transactions],
        anomalies=[TransactionSchema.model_validate(t) for t in anomalies],
        category_breakdown=category_breakdown,
        narrative=narrative,
        risk_level=risk_level,
    )


# ── GET /jobs ──────────────────────────────────────────────────────────────────

@router.get("", response_model=List[JobListItem])
def list_jobs(
    status: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    q = db.query(Job)
    if status:
        q = q.filter(Job.status == status)
    jobs = q.order_by(Job.created_at.desc()).all()
    return [
        JobListItem(
            job_id=j.id,
            filename=j.filename,
            status=j.status,
            row_count_clean=j.row_count_clean,
            created_at=j.created_at,
        )
        for j in jobs
    ]
