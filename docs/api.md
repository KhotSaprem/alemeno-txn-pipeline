# API Reference

Base URL: `http://localhost:8000`

All endpoints return JSON. Dates are ISO 8601. UUIDs are standard hyphenated strings.

---

## POST /jobs/upload

Upload a CSV file to start a processing job. Returns immediately with a job ID — processing happens in the background.

**Request**

Multipart form upload. Field name must be `file`.

```bash
curl -s -X POST \
  -F "file=@transactions.csv" \
  http://localhost:8000/jobs/upload
```

**Response — 202 Accepted**

```json
{
  "job_id": "3b4e1f2a-84c3-4d1e-9f77-abc123def456"
}
```

**Error responses**

- `400` — file is not a CSV, or exceeds the configured size limit
- `422` — no file provided in the request

---

## GET /jobs/{job_id}/status

Check the current status of a job. Once completed, the response includes a high-level summary.

```bash
curl -s http://localhost:8000/jobs/3b4e1f2a-84c3-4d1e-9f77-abc123def456/status
```

**Response — 200 OK (job in progress)**

```json
{
  "job_id": "3b4e1f2a-84c3-4d1e-9f77-abc123def456",
  "status": "processing",
  "filename": "/app/data/uploads/9f1c2e3d.csv",
  "row_count_raw": null,
  "row_count_clean": null,
  "created_at": "2024-09-04T10:22:01",
  "completed_at": null,
  "error_message": null,
  "summary": null
}
```

**Response — 200 OK (job completed)**

```json
{
  "job_id": "3b4e1f2a-84c3-4d1e-9f77-abc123def456",
  "status": "completed",
  "filename": "/app/data/uploads/9f1c2e3d.csv",
  "row_count_raw": 120,
  "row_count_clean": 117,
  "created_at": "2024-09-04T10:22:01",
  "completed_at": "2024-09-04T10:22:18",
  "error_message": null,
  "summary": {
    "total_spend_inr": "48250.00",
    "total_spend_usd": "320.50",
    "top_merchants": [
      {"name": "Amazon", "total": 12400.0},
      {"name": "Swiggy", "total": 8750.0},
      {"name": "IRCTC", "total": 6200.0}
    ],
    "anomaly_count": 4,
    "narrative": "Spending this period was dominated by e-commerce and food delivery, with four transactions flagged as anomalies. The presence of USD-denominated transactions at domestic merchants warrants a closer look.",
    "risk_level": "medium"
  }
}
```

**Status values**

| Status | Meaning |
|--------|---------|
| pending | Job created, not yet picked up by a worker |
| processing | Worker is actively running the pipeline |
| completed | All stages finished successfully |
| failed | An unrecoverable error occurred; see `error_message` |

**Error responses**

- `404` — job ID not found

---

## GET /jobs/{job_id}/results

Retrieve full results for a completed job: all cleaned transactions, flagged anomalies, per-category spend breakdown, and the narrative summary.

```bash
curl -s http://localhost:8000/jobs/3b4e1f2a-84c3-4d1e-9f77-abc123def456/results
```

**Response — 200 OK**

```json
{
  "job_id": "3b4e1f2a-84c3-4d1e-9f77-abc123def456",
  "transactions": [
    {
      "id": "a1b2c3d4-...",
      "txn_id": "TXN001",
      "date": "2024-09-04",
      "merchant": "Amazon",
      "amount": "1299.00",
      "currency": "INR",
      "status": "COMPLETED",
      "category": "Shopping",
      "account_id": "ACC001",
      "is_anomaly": false,
      "anomaly_reason": null,
      "llm_category": "Shopping",
      "llm_failed": false
    }
  ],
  "anomalies": [
    {
      "id": "e5f6g7h8-...",
      "txn_id": "TXN047",
      "date": "2024-09-02",
      "merchant": "Swiggy",
      "amount": "150.00",
      "currency": "USD",
      "status": "COMPLETED",
      "category": "Food",
      "account_id": "ACC003",
      "is_anomaly": true,
      "anomaly_reason": "currency_mismatch",
      "llm_category": null,
      "llm_failed": false
    }
  ],
  "category_breakdown": [
    {"category": "Shopping", "total_amount": "14250.00"},
    {"category": "Food", "total_amount": "9800.00"},
    {"category": "Travel", "total_amount": "6200.00"},
    {"category": "Transport", "total_amount": "3100.00"},
    {"category": "Uncategorised", "total_amount": "1200.00"}
  ],
  "narrative": "Spending this period was dominated by e-commerce and food delivery, with four transactions flagged as anomalies.",
  "risk_level": "medium"
}
```

**Anomaly reasons**

| Value | Meaning |
|-------|---------|
| statistical_outlier | Amount is more than 3x the median for that account |
| currency_mismatch | USD transaction at a domestic-only merchant |
| statistical_outlier,currency_mismatch | Both conditions apply |

**Error responses**

- `404` — job ID not found
- `409` — job exists but has not completed yet

---

## GET /jobs

List all jobs, most recent first. Optionally filter by status.

```bash
# All jobs
curl -s http://localhost:8000/jobs

# Only completed jobs
curl -s "http://localhost:8000/jobs?status=completed"

# Only failed jobs
curl -s "http://localhost:8000/jobs?status=failed"
```

**Query parameters**

| Parameter | Type | Description |
|-----------|------|-------------|
| status | string | Optional. Filter by job status (pending, processing, completed, failed) |

**Response — 200 OK**

```json
[
  {
    "job_id": "3b4e1f2a-84c3-4d1e-9f77-abc123def456",
    "filename": "/app/data/uploads/9f1c2e3d.csv",
    "status": "completed",
    "row_count_clean": 117,
    "created_at": "2024-09-04T10:22:01"
  },
  {
    "job_id": "7c8d9e0f-...",
    "filename": "/app/data/uploads/2a3b4c5d.csv",
    "status": "failed",
    "row_count_clean": null,
    "created_at": "2024-09-04T09:15:44"
  }
]
```

---

## Health check

```bash
curl -s http://localhost:8000/
# {"status": "ok"}
```

---

## End-to-end example

The following sequence uploads a file and waits for processing to finish using a simple shell loop:

```bash
JOB_ID=$(curl -s -F "file=@transactions.csv" http://localhost:8000/jobs/upload | python3 -c "import sys,json; print(json.load(sys.stdin)['job_id'])")

echo "Job submitted: $JOB_ID"

while true; do
  STATUS=$(curl -s http://localhost:8000/jobs/$JOB_ID/status | python3 -c "import sys,json; print(json.load(sys.stdin)['status'])")
  echo "Status: $STATUS"
  if [ "$STATUS" = "completed" ] || [ "$STATUS" = "failed" ]; then
    break
  fi
  sleep 2
done

curl -s http://localhost:8000/jobs/$JOB_ID/results | python3 -m json.tool
```
