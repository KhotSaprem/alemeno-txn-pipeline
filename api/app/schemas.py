from __future__ import annotations

import uuid
from datetime import date as date_, datetime
from decimal import Decimal
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


# ── Job Summary ────────────────────────────────────────────────────────────────

class JobSummarySchema(BaseModel):
    total_spend_inr: Optional[Decimal]
    total_spend_usd: Optional[Decimal]
    top_merchants: Optional[Any]
    anomaly_count: Optional[int]
    narrative: Optional[str]
    risk_level: Optional[str]

    model_config = {"from_attributes": True}


# ── Job responses ──────────────────────────────────────────────────────────────

class JobCreateResponse(BaseModel):
    job_id: uuid.UUID


class JobStatusResponse(BaseModel):
    job_id: uuid.UUID
    status: str
    filename: str
    row_count_raw: Optional[int] = None
    row_count_clean: Optional[int] = None
    created_at: datetime
    completed_at: Optional[datetime] = None
    error_message: Optional[str] = None
    summary: Optional[JobSummarySchema] = None

    model_config = {"from_attributes": True}


class JobListItem(BaseModel):
    job_id: uuid.UUID
    filename: str
    status: str
    row_count_clean: Optional[int] = None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── Transaction ────────────────────────────────────────────────────────────────

class TransactionSchema(BaseModel):
    id: uuid.UUID
    txn_id: Optional[str] = None
    date: Optional[date_] = None
    merchant: Optional[str] = None
    amount: Optional[Decimal] = None
    currency: Optional[str] = None
    status: Optional[str] = None
    category: Optional[str] = None
    account_id: Optional[str] = None
    is_anomaly: bool
    anomaly_reason: Optional[str] = None
    llm_category: Optional[str] = None
    llm_failed: bool

    model_config = {"from_attributes": True}


# ── Results response ───────────────────────────────────────────────────────────

class CategorySpend(BaseModel):
    category: str
    total_amount: Decimal


class JobResultsResponse(BaseModel):
    job_id: uuid.UUID
    transactions: List[TransactionSchema]
    anomalies: List[TransactionSchema]
    category_breakdown: List[CategorySpend]
    narrative: Optional[str] = None
    risk_level: Optional[str] = None
