# Local operations runbook

Operational guide for running, checking, and maintaining AURA-IPO locally with SQLite or Docker Compose (`PostgreSQL 16` via `pg8000==1.31.8`).

## Install (once per machine)

Needs Python 3.12, Node.js 22 and Git. From the repository root:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r backend/requirements.lock
.venv\Scripts\python -m pip install -e backend --no-deps
cd web; npm ci; cd ..
```

On Linux or macOS use `.venv/bin/python`. Run every `python` command below with the virtual environment's Python (or activate it first).

## Start and stop (local Python runtime)

1. Verify environment and kit checksums:
   - `python tools/verify_kit.py` (`datasets/MANIFEST.json: 61/61 verified`)
   - `python tools/licence_gate.py` and `python tools/no_float_lint.py`
2. Configure a git-ignored `.env` (or environment variables):
   - Optional data root: `AURA_DATA_ROOT` (defaults to `D:/aura-ipo-data` if `D:/` exists, else `./.local_data`).
   - Database & artifacts: `DATABASE_URL` and `ARTIFACT_DIR` default under `<data_root>`.
   - Demo helpers (local only): `ALLOW_ACTING_USER_HEADER=true`, `AURA_DEMO_PASSWORD=<local demo passphrase>`, `LLM_MODE=off`.
3. Run database migrations from `backend/`:
   - `python -m alembic upgrade head` (applies revisions `0001` through `3001`).
4. Build the static frontend in `web/` (`npm run build`) and launch from repository root:
   - `python run.py` (serves API + UI at `http://127.0.0.1:8000`).

## Start and stop (Docker Compose + PostgreSQL)

1. Set `POSTGRES_PASSWORD` and `SECRET_MASTER_KEY` in the shell environment before invoking Compose (never commit `.env`):
   ```powershell
   $env:POSTGRES_PASSWORD=[guid]::NewGuid().ToString('N')
   $env:SECRET_MASTER_KEY=[guid]::NewGuid().ToString('N')
   ```
   Preserve the same `POSTGRES_PASSWORD` across restarts of an existing data volume.
2. Validate config and start services:
   - `docker compose config --quiet`
   - `docker compose up -d --build` (or `make -f Makefile.docker up`)
3. Check probes and alerts against port `8080`:
   - `python ops/check_health.py --base-url http://127.0.0.1:8080`
4. Stop containers:
   - `docker compose down` (or `make -f Makefile.docker down`).

## Health, alerts, and public mode

- Probes: `GET /healthz`, `GET /readyz` (verifies database connection, Alembic head revision `3001`, and writable `ARTIFACT_DIR`), `GET /metrics` (JSON or `?format=prometheus`), and `GET /alerts`.
- `ops/check_health.py` evaluates service health, readiness, queue depth (`<= 50`), HTTP 5xx error rate (`< 5%` when requests `>= 20`), artifact disk usage (`< 80%`), audit chain integrity across all deals, and provider quota/breaker status (`ops/ALERT_RULES.md`).
- When `PUBLIC_MODE=true`, general write routes return `403 PUBLIC_MODE_READ_ONLY`, document uploads require a configured `X-Upload-Code` (when `UPLOAD_REQUIRES_CODE=true`) or signed session within `UPLOADS_PER_IP_PER_DAY`, and `purge_expired_public_artifacts()` cleans staging files older than `RETENTION_DAYS`.

## Backup and restore (PostgreSQL)

With Compose running, dump PostgreSQL and archive `ARTIFACT_DIR` atomically:
- Dump DB: `docker compose exec -T db pg_dump -U aura -Fc aura_ipo > aura_ipo.dump`
- Copy `<data_root>/artifacts` alongside the dump.
- Restore only into an isolated empty database while API traffic is stopped, then run `/readyz` and `/api/v1/deals/{id}/audit/verify`. **UNVERIFIED:** restore drill has not been executed end to end on this host.

## Secret keys and rotation

- Sign in as `ADMIN` and use `/api/v1/admin/keys` (`POST`, `DELETE`, `POST .../test`) to manage provider API keys. Keys are encrypted at rest with Fernet (`SECRET_MASTER_KEY`) and are never returned or logged (`test_p6_security_pass.py`).
- `SECRET_MASTER_KEY` rotation requires a dedicated re-encryption migration tool before changing the key on an existing database; do not swap `SECRET_MASTER_KEY` in place.

## Verify audit chain

Query `GET /api/v1/deals/{deal_id}/audit/verify` as an authorised user (`AUDITOR`, `CHECKER`, `APPROVER`, or `ADMIN`) or run `GET /alerts` (`evaluate_alerts` checks every deal in the database). Any `valid: false` finding blocks approval until investigated.
