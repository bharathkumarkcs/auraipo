# Local Monitoring and Alert Rules

Local operational monitoring only (no external cloud monitoring or SaaS integration).

## Commands and endpoints

- Live check script: `python ops/check_health.py --base-url http://127.0.0.1:8000`
- Endpoints queried: `/healthz`, `/readyz`, `/metrics`, `/alerts` (`backend/app/api/routes_observability.py`, `backend/app/observability/alerts.py`)

## Active rules

| Signal | Source | Implemented threshold / condition | Alert code |
|---|---|---|---|
| Liveness | `GET /healthz` | `result.healthy` is not `true` or HTTP != `200` | Probe fail (`check_health.py`) |
| Readiness | `GET /readyz` | Database, migrations (`3001`), or artifact directory check fails | `NOT_READY` |
| Queue failed / stuck | `GET /alerts` & `GET /metrics` | Any `FAILED` job, job `PENDING`/`PROCESSING` > `300s`, or depth > `--max-queue-depth` (default `50`) | `JOB_FAILED`, `QUEUE_STUCK` |
| Audit hash chain | `GET /alerts` (`verify_chain`) | Any deal in `deals` table fails `seq` / `prev_hash` / `hash` verification | `AUDIT_CHAIN_BROKEN` |
| Artifact volume disk | `GET /alerts` (`shutil.disk_usage`) | Used disk percentage >= `80%` on active `ARTIFACT_DIR` | `DISK_HIGH`, `DISK_UNAVAILABLE` |
| HTTP 5xx error rate | `GET /alerts` & `GET /metrics` | Requests >= `20` and 5xx ratio >= `5%` | `ERROR_RATE_HIGH` |
| AI provider quota / breaker | `GET /alerts` (`provider_status_fn`) | `quota_out` or `breaker_open` is truthy (`deterministic fallback active`) | `PROVIDER_QUOTA_OUT`, `BREAKER_OPEN` |
