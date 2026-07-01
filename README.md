# Transaction Processing Pipeline

A backend service that accepts dirty CSV exports of financial transactions, cleans them, detects anomalies, and uses Gemini to classify and summarise the data. Jobs are processed asynchronously — you upload a file, get a job ID back immediately, and poll for results.

## Stack

- FastAPI (API layer)
- Celery + Redis (async job queue)
- PostgreSQL (persistence)
- Google Gemini 2.5 Flash-Lite (classification and narrative generation)
- Docker Compose (single-command setup)

## Getting started

Clone the repo and copy the example env file:

```bash
git clone <repo-url>
cd <repo-dir>
cp .env.example .env
```

Open `.env` and set your `GEMINI_API_KEY`. Everything else works with the defaults.

Then bring up the full stack:

```bash
docker compose up --build
```

This starts five services:

| Service | Port | Description |
|---------|------|-------------|
| api | 8000 | FastAPI application |
| worker | - | Celery worker (2 concurrent processes) |
| db | 5432 | PostgreSQL 16 |
| redis | 6379 | Redis 7 (broker + result backend) |
| flower | 5555 | Celery monitoring UI |

The API is ready when you see `Application startup complete` in the logs. No manual migration steps are needed — tables are created on startup.

## Quick walkthrough

Upload a CSV and get a job ID:

```bash
curl -s -F "file=@transactions.csv" http://localhost:8000/jobs/upload
# {"job_id": "3b4e1f2a-..."}
```

Poll until the status is `completed`:

```bash
curl -s http://localhost:8000/jobs/3b4e1f2a-.../status
```

Fetch the full results:

```bash
curl -s http://localhost:8000/jobs/3b4e1f2a-.../results
```

See all jobs (optional status filter):

```bash
curl -s "http://localhost:8000/jobs?status=completed"
```

Interactive API docs are available at `http://localhost:8000/docs`.

## CSV format

The pipeline is tolerant of messy input. Expected columns:

| Column | Notes |
|--------|-------|
| txn_id | Transaction reference |
| date | DD-MM-YYYY, YYYY/MM/DD, or YYYY-MM-DD |
| merchant | Merchant name |
| amount | Numeric; leading `$` is stripped automatically |
| currency | Any value; normalised to uppercase |
| status | Any value; normalised to uppercase |
| category | Blank rows are classified by the LLM |
| account_id | Used for per-account anomaly detection |

Exact duplicate rows are dropped. Rows with unparseable dates have their date set to null rather than being discarded.

## How the pipeline works

When a CSV is uploaded, a Celery task runs the following stages in order:

1. Load the CSV from disk into a pandas DataFrame
2. Clean — normalise dates, strip currency symbols, uppercase status/currency, fill blank categories
3. Anomaly detection — flag statistical outliers (amount > 3x per-account median) and currency mismatches (USD transactions at domestic-only merchants like Swiggy, Ola, IRCTC)
4. LLM classification — send all still-uncategorised rows to Gemini in a single batched prompt; valid categories are Food, Shopping, Travel, Transport, Utilities, Cash Withdrawal, Entertainment, Other
5. Persist all transaction rows to PostgreSQL
6. LLM narrative — ask Gemini for a summary with total spend by currency, top merchants, anomaly count, a short narrative paragraph, and a risk level (low / medium / high)
7. Persist the job summary and mark the job as completed

If the LLM fails after 3 retries, affected rows are marked `llm_failed=true` and the job continues. The pipeline never hard-fails because of an LLM error.

## Architecture

```
Client
  |
  v
FastAPI (api:8000)
  |-- POST /jobs/upload --> saves CSV, creates Job row, enqueues task
  |-- GET  /jobs/{id}/status
  |-- GET  /jobs/{id}/results
  |-- GET  /jobs
  |
  v
Redis (broker)
  |
  v
Celery Worker
  |-- cleaning.clean_dataframe()
  |-- anomaly.flag_anomalies()
  |-- llm.classify_batch()
  |-- llm.generate_narrative()
  |
  v
PostgreSQL
  |-- jobs
  |-- transactions
  |-- job_summaries
```

## Environment variables

| Variable | Description |
|----------|-------------|
| DATABASE_URL | SQLAlchemy-compatible Postgres connection string |
| CELERY_BROKER_URL | Redis URL for the task broker |
| CELERY_RESULT_BACKEND | Redis URL for task result storage |
| GEMINI_API_KEY | Google AI Studio API key |
| LLM_MODEL | Gemini model name (default: gemini-2.5-flash-lite) |
| UPLOAD_DIR | Path inside the container where CSVs are stored |
| MAX_UPLOAD_MB | Maximum upload size in megabytes (default: 10) |

## Monitoring

Flower runs at `http://localhost:5555` and shows active workers, task history, and queue depth. Useful for confirming a job was received and watching it move through states.

## Scaling notes

The current setup runs a single worker with two processes. To scale horizontally, run additional worker containers — they all pull from the same Redis queue and share the same Postgres database. The main bottlenecks under load would be:

- Gemini API rate limits (15 RPM on the free tier for Flash-Lite)
- Postgres connection pool exhaustion if many workers run concurrently — mitigated by using `pool_pre_ping` and keeping sessions short-lived inside each task
- Disk I/O for CSV storage — UPLOAD_DIR can be pointed at a shared volume or object storage path without any code changes
