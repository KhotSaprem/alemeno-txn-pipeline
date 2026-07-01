# AI-Powered Transaction Processing Pipeline

Backend + DevOps assignment for Alemeno.

## Stack
FastAPI · PostgreSQL · Celery + Redis · Gemini 1.5 Flash · Docker Compose

## Setup (single command)
```bash
cp .env.example .env        # fill in GEMINI_API_KEY
docker compose up --build
```
This starts: `db` (Postgres), `redis`, `api` (FastAPI on :8000), `worker`
(Celery), `flower` (Celery monitoring UI on :5555).

## Endpoints
```bash
curl -F "file=@data/transactions.csv" http://localhost:8000/jobs/upload
curl http://localhost:8000/jobs/<job_id>/status
curl http://localhost:8000/jobs/<job_id>/results
curl http://localhost:8000/jobs?status=completed
```

## Architecture
See `docs/architecture.drawio`.

## Scaling notes
(to be filled in for the video — see Bottlenecks & Scale section)
