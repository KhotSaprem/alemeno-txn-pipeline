import pandas as pd

DOMESTIC_ONLY_MERCHANTS = {"swiggy", "ola", "irctc"}


def flag_anomalies(df: pd.DataFrame) -> pd.DataFrame:
    """
    Add is_anomaly (bool) and anomaly_reason (str) columns.

    Rules:
    1. Statistical outlier  — amount > 3× per-account_id median.
    2. Currency mismatch    — currency==USD with a domestic-only merchant.
    """
    df = df.copy()
    df["is_anomaly"] = False
    df["anomaly_reason"] = None

    # ── Rule 1: statistical outlier ────────────────────────────────────────────
    if "account_id" in df.columns and "amount" in df.columns:
        medians = df.groupby("account_id")["amount"].transform("median")
        outlier_mask = df["amount"] > (3 * medians)
        df.loc[outlier_mask, "is_anomaly"] = True
        df.loc[outlier_mask, "anomaly_reason"] = "statistical_outlier"

    # ── Rule 2: currency mismatch ──────────────────────────────────────────────
    if "currency" in df.columns and "merchant" in df.columns:
        usd_mask = df["currency"].str.upper() == "USD"
        domestic_mask = df["merchant"].str.lower().isin(DOMESTIC_ONLY_MERCHANTS)
        mismatch_mask = usd_mask & domestic_mask

        # Append reason — don't overwrite existing statistical_outlier
        def _append_reason(row):
            if not mismatch_mask[row.name]:
                return row["anomaly_reason"]
            existing = row["anomaly_reason"]
            if existing and existing != "currency_mismatch":
                return f"{existing},currency_mismatch"
            return "currency_mismatch"

        df.loc[mismatch_mask, "is_anomaly"] = True
        df["anomaly_reason"] = df.apply(_append_reason, axis=1)

    return df
