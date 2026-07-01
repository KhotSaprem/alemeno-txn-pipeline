import logging
import uuid
from datetime import datetime
from decimal import Decimal

import pandas as pd

from app.celery_app import celery_app
from app.database import SessionLocal
from app.models import Job, JobSummary, Transaction
from app.tasks import cleaning, anomaly, llm

logger = logging.getLogger(__name__)


@celery_app.task(name="tasks.process_job")
def process_job(job_id: str):
    """Full pipeline: CSV -> clean -> anomaly -> LLM -> persist -> summary."""
    db = SessionLocal()
    try:
        job = db.query(Job).filter(Job.id == uuid.UUID(job_id)).first()
        if not job:
            logger.error("Job %s not found", job_id)
            return

        # ── Mark processing ────────────────────────────────────────────────────
        job.status = "processing"
        db.commit()

        # ── 1. Load CSV ────────────────────────────────────────────────────────
        df = pd.read_csv(job.filename)

        # ── 2. Clean ───────────────────────────────────────────────────────────
        df, row_count_raw, row_count_clean = cleaning.clean_dataframe(df)
        job.row_count_raw = row_count_raw
        job.row_count_clean = row_count_clean
        db.commit()

        # ── 3. Anomaly detection ───────────────────────────────────────────────
        df = anomaly.flag_anomalies(df)

        # ── 4. LLM classification (only uncategorised rows) ────────────────────
        uncategorised_mask = df["category"] == "Uncategorised"
        llm_failed_ids: set = set()

        if uncategorised_mask.any():
            rows_to_classify = df[uncategorised_mask][
                ["txn_id", "merchant", "amount"]
            ].to_dict(orient="records")

            classifications = llm.classify_batch(rows_to_classify)
            # Build lookup by txn_id
            cat_map = {}
            failed_map = {}
            for item in classifications:
                tid = str(item.get("txn_id", ""))
                cat_map[tid] = item.get("category", "Uncategorised")
                if item.get("llm_failed"):
                    failed_map[tid] = True

            for idx, row in df[uncategorised_mask].iterrows():
                tid = str(row.get("txn_id", ""))
                if tid in cat_map:
                    df.at[idx, "category"] = cat_map[tid]
                if tid in failed_map:
                    llm_failed_ids.add(idx)

        # ── 5. Persist transactions ────────────────────────────────────────────
        transactions = []
        for _, row in df.iterrows():
            txn = Transaction(
                job_id=job.id,
                txn_id=_safe_str(row.get("txn_id")),
                date=row.get("date") if not _is_nat(row.get("date")) else None,
                merchant=_safe_str(row.get("merchant")),
                amount=Decimal(str(row["amount"])) if pd.notna(row.get("amount")) else None,
                currency=_safe_str(row.get("currency")),
                status=_safe_str(row.get("status")),
                category=_safe_str(row.get("category")),
                account_id=_safe_str(row.get("account_id")),
                is_anomaly=bool(row.get("is_anomaly", False)),
                anomaly_reason=_safe_str(row.get("anomaly_reason")),
                llm_failed=row.name in llm_failed_ids,
            )
            transactions.append(txn)

        db.bulk_save_objects(transactions)
        db.commit()

        # ── 6. Generate narrative ──────────────────────────────────────────────
        # Compute summary stats for the LLM
        spend_by_currency = (
            df.groupby("currency")["amount"].sum().dropna().to_dict()
            if "currency" in df.columns else {}
        )
        top_merchants = []
        if "merchant" in df.columns:
            top_merchants = (
                df.groupby("merchant")["amount"]
                .sum()
                .nlargest(3)
                .reset_index()
                .rename(columns={"merchant": "name", "amount": "total"})
                .to_dict(orient="records")
            )

        anomaly_count = int(df["is_anomaly"].sum()) if "is_anomaly" in df.columns else 0

        summary_stats = {
            "total_spend_by_currency": {k: float(v) for k, v in spend_by_currency.items()},
            "top_3_merchants": [
                {**m, "total": float(m["total"])} for m in top_merchants
            ],
            "anomaly_count": anomaly_count,
        }

        narrative_result = llm.generate_narrative(summary_stats)

        # ── 7. Persist JobSummary ──────────────────────────────────────────────
        total_inr = spend_by_currency.get("INR", spend_by_currency.get("inr"))
        total_usd = spend_by_currency.get("USD", spend_by_currency.get("usd"))

        job_summary = JobSummary(
            job_id=job.id,
            total_spend_inr=Decimal(str(total_inr)) if total_inr is not None else None,
            total_spend_usd=Decimal(str(total_usd)) if total_usd is not None else None,
            top_merchants=top_merchants,
            anomaly_count=anomaly_count,
            narrative=narrative_result.get("narrative", "unavailable"),
            risk_level=narrative_result.get("risk_level", "unknown"),
        )
        db.add(job_summary)

        job.status = "completed"
        job.completed_at = datetime.utcnow()
        db.commit()

    except Exception as exc:
        logger.exception("Unrecoverable error for job %s: %s", job_id, exc)
        try:
            job = db.query(Job).filter(Job.id == uuid.UUID(job_id)).first()
            if job:
                job.status = "failed"
                job.error_message = str(exc)
                db.commit()
        except Exception:
            pass
    finally:
        db.close()


def _safe_str(val) -> str | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    return s if s not in ("nan", "None", "") else None


def _is_nat(val) -> bool:
    try:
        return pd.isna(val)
    except (TypeError, ValueError):
        return False
