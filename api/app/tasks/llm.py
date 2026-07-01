import json
import logging
import re
from typing import Any, Dict, List

import google.generativeai as genai
from tenacity import retry, stop_after_attempt, wait_exponential

from app.config import settings

logger = logging.getLogger(__name__)

VALID_CATEGORIES = {
    "Food", "Shopping", "Travel", "Transport",
    "Utilities", "Cash Withdrawal", "Entertainment", "Other",
}

_model = None


def _get_model():
    global _model
    if _model is None:
        genai.configure(api_key=settings.GEMINI_API_KEY)
        _model = genai.GenerativeModel(settings.LLM_MODEL)
    return _model


def _strip_fences(text: str) -> str:
    """Remove ```json ... ``` or ``` ... ``` fences if present."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    return text.strip()


@retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
def _call_llm(prompt: str) -> str:
    response = _get_model().generate_content(prompt)
    return response.text


def classify_batch(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Classify a batch of uncategorised transactions.

    Sends ONE prompt (chunked at 40 rows) and returns list of
    {txn_id, category}. On final failure marks llm_failed=True.
    """
    if not rows:
        return []

    chunk_size = 40
    results: List[Dict[str, Any]] = []

    for i in range(0, len(rows), chunk_size):
        chunk = rows[i : i + chunk_size]
        row_lines = "\n".join(
            f"- txn_id: {r.get('txn_id', '')}, merchant: {r.get('merchant', '')}, "
            f"amount: {r.get('amount', '')}"
            for r in chunk
        )
        prompt = (
            "You are a financial transaction classifier.\n"
            "Return raw JSON only, no markdown fences, no commentary.\n\n"
            f"Classify each transaction into exactly one of these categories: "
            f"{', '.join(sorted(VALID_CATEGORIES))}.\n\n"
            "Transactions:\n"
            f"{row_lines}\n\n"
            'Return a JSON array: [{"txn_id": "...", "category": "..."}]'
        )

        try:
            raw = _call_llm(prompt)
            parsed = json.loads(_strip_fences(raw))
            if isinstance(parsed, list):
                results.extend(parsed)
            else:
                raise ValueError("Expected a JSON array")
        except Exception as exc:
            logger.error("LLM classify_batch failed for chunk %d: %s", i // chunk_size, exc)
            # Mark this chunk's rows as failed
            for r in chunk:
                results.append({"txn_id": r.get("txn_id", ""), "category": "Uncategorised", "llm_failed": True})

    return results


def generate_narrative(summary_stats: Dict[str, Any]) -> Dict[str, Any]:
    """
    Ask the LLM to produce a JSON narrative summary.

    On failure returns safe defaults rather than raising.
    """
    prompt = (
        "You are a financial analyst. "
        "Return raw JSON only, no markdown fences, no commentary.\n\n"
        "Given the following transaction summary statistics, produce a JSON object "
        "with these exact keys: total_spend_by_currency, top_3_merchants, "
        "anomaly_count, narrative (2-3 sentences), risk_level (low/medium/high).\n\n"
        f"Stats:\n{json.dumps(summary_stats, default=str)}"
    )

    try:
        raw = _call_llm(prompt)
        return json.loads(_strip_fences(raw))
    except Exception as exc:
        logger.error("LLM generate_narrative failed: %s", exc)
        return {
            "total_spend_by_currency": summary_stats.get("total_spend_by_currency", {}),
            "top_3_merchants": summary_stats.get("top_3_merchants", []),
            "anomaly_count": summary_stats.get("anomaly_count", 0),
            "narrative": "unavailable",
            "risk_level": "unknown",
        }
