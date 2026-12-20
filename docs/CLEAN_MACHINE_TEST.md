# Clean-machine startup checklist

Checklist for starting AURA-IPO from a fresh clone without assuming a `D:` drive or pre-built caches.

## Data-root fallback (no `D:` drive required)

- `backend/app/config.py` (`get_data_root()`) and `docker-compose.yml` resolve the local data root in this order:
  1. `AURA_DATA_ROOT` environment variable, if set
  2. `D:/aura-ipo-data` on Windows when `D:/` exists
  3. `./.local_data` inside the repository root otherwise
- Default SQLite database: `<data_root>/db/aura_ipo.sqlite` (overridden by `DATABASE_URL`).
- Default artifact directory: `<data_root>/artifacts` (overridden by `ARTIFACT_DIR`).

## Local Python startup procedure

1. Create a Python 3.12 virtual environment in the checkout root:
   - Windows: `py -3.12 -m venv .venv`
   - Linux/macOS: `python3.12 -m venv .venv`
2. Install pinned dependencies and editable backend package:
   - `.venv\Scripts\python -m pip install -r backend/requirements.lock`
   - `.venv\Scripts\python -m pip install -e backend --no-deps`
3. Install web dependencies and build the static bundle (`npm ci` and `npm run build` in `web/`).
4. Verify the kit (`python tools/verify_kit.py`):
   - `datasets/MANIFEST.json` must report `61/61 verified (missing=0, corrupt=0)`.
   - `samples/MANIFEST.json` lists optional public offer PDFs that are not stored in Git (`NOT_DOWNLOADED` is separated from `CORRUPT`). Fetch public documents with `python tools/fetch_samples.py` or download any host-blocked document manually using the URL in `samples/MANIFEST.json`.
5. Run database migrations from `backend/`:
   - `python -m alembic upgrade head` (applies `0001`..`3001` cleanly from empty).
6. Start the server from the repository root:
   - `python run.py` (or set `ALLOW_ACTING_USER_HEADER=true` / `AURA_DEMO_PASSWORD` in local `.env` for demo login).
7. Verify `/healthz` and `/readyz` return HTTP 200.

## Docker Compose startup procedure

1. Export required local secrets (never commit `.env`):
   - `POSTGRES_PASSWORD=<local secret>`
   - `SECRET_MASTER_KEY=<local 32+ char secret>`
   - Optional: `AURA_DATA_ROOT=./.local_data`
2. Validate Compose configuration: `docker compose config --quiet` (exits `0`).
3. Build and start PostgreSQL, migration job, API, and Nginx web frontend:
   - `docker compose up -d --build` (or `make -f Makefile.docker up`)
4. Verify migrations and probes:
   - `docker compose logs migrate --no-color` shows `PostgresqlImpl` running upgrades through `3001 (head)`.
   - `python ops/check_health.py --base-url http://127.0.0.1:8080` passes `/healthz`, `/readyz`, `/metrics`, and `/alerts`.
5. Stop containers cleanly when done:
   - `docker compose down` (or `make -f Makefile.docker down`).

## Observed results on this machine

| Step | Command | Measured result | Status |
|---|---|---|---|
| Python & venv | `.venv\Scripts\python -c "import app; print(app.__file__)"` | Loads `aura-ipo-git/backend/app/__init__.py` | PASS |
| Kit checksums | `.venv\Scripts\python tools/verify_kit.py` | `datasets/MANIFEST.json: 61/61 verified (missing=0, corrupt=0)`; `samples/MANIFEST.json: 0/12 verified, 12 not downloaded, 0 corrupt` | PASS (datasets clean; 12 PDFs not downloaded) |
| Local migrations | `cd backend && ..\.venv\Scripts\python -m alembic upgrade head` | Upgraded empty SQLite schema `-> 0001 -> 0002 -> 0003 -> 0004 -> 3001` | PASS |
| Local server startup | `python run.py` + `GET /healthz` | HTTP `200` (`healthy: true`) in `4.39s` with temporary `AURA_DATA_ROOT` (no `D:` drive) | PASS |
| Compose YAML validation | `docker compose config --quiet` | Exit `0` | PASS |
| Full Compose stack (`db` + `api` + `web`) | `docker compose up -d --build` | Not run: Docker CLI `29.7` installed, but Docker Desktop Linux engine pipe (`dockerDesktopLinuxEngine`) was not started on host | NOT RUN (requires starting Docker Desktop daemon) |
