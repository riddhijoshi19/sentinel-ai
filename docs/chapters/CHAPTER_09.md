# Chapter 9 — Scalable AI Infrastructure

## Learning Objectives
- Redis broker, rate limiting, and bounded TTL caching
- Celery background worker configuration (`task_acks_late`, `task_reject_on_worker_lost`)
- Durable job lifecycle (`queued`, `running`, `awaiting_review`, `completed`, `failed`, `cancelled`)
- Argon2id password hashing and JWT authentication (`PyJWT`)
- Role-based access control (`viewer`, `investigator`, `reviewer`, `admin`) and ownership checks
- Server-Sent Events (SSE) with replayable event logs

## Architecture Changes
- Added `redis:7-alpine` to `compose.yaml`.
- Added `src/sentinel_ai/core/security.py`, `src/sentinel_ai/core/rate_limit.py`, `src/sentinel_ai/services/jobs.py`, `src/sentinel_ai/workers/celery_app.py`, and `src/sentinel_ai/api/auth.py`.
- Added async job, status, evidence, review, SSE event stream, and cancellation endpoints to `src/sentinel_ai/api/incidents.py`.

## Limitations
- `JobStore` uses an in-memory store interface in this chapter because Chapter 6 PostgreSQL tables were not yet created; it is designed for drop-in PostgreSQL persistence.
