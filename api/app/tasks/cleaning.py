import logging
from typing import Tuple

import pandas as pd

logger = logging.getLogger(__name__)


def _parse_date(value: str):
    """Try DD-MM-YYYY first, then YYYY/MM/DD, then ISO YYYY-MM-DD. Return None on failure."""
    for fmt in ("%d-%m-%Y", "%Y/%m/%d", "%Y-%m-%d"):
        try:
            return pd.to_datetime(value, format=fmt).date()
        except (ValueError, TypeError):
            continue
    logger.warning("Unparseable date value: %r — skipping row date", value)
    return None


def clean_dataframe(df: pd.DataFrame) -> Tuple[pd.DataFrame, int, int]:
    """
    Normalise a raw transactions DataFrame.

    Returns (clean_df, row_count_raw, row_count_clean).
    """
    row_count_raw = len(df)

    # ── Dates ──────────────────────────────────────────────────────────────────
    if "date" in df.columns:
        df["date"] = df["date"].astype(str).apply(_parse_date)

    # ── Amount ─────────────────────────────────────────────────────────────────
    if "amount" in df.columns:
        df["amount"] = (
            df["amount"]
            .astype(str)
            .str.replace(r"^\$", "", regex=True)
            .str.strip()
        )
        df["amount"] = pd.to_numeric(df["amount"], errors="coerce")

    # ── Uppercase fields ───────────────────────────────────────────────────────
    for col in ("currency", "status"):
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip().str.upper()

    # ── Category fill ──────────────────────────────────────────────────────────
    if "category" in df.columns:
        df["category"] = df["category"].astype(str).str.strip()
        df["category"] = df["category"].replace({"": "Uncategorised", "nan": "Uncategorised"})
        df["category"] = df["category"].fillna("Uncategorised")
    else:
        df["category"] = "Uncategorised"

    # ── Drop exact duplicates ──────────────────────────────────────────────────
    df = df.drop_duplicates()

    row_count_clean = len(df)
    return df.reset_index(drop=True), row_count_raw, row_count_clean
