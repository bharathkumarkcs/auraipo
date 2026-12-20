#!/usr/bin/env bash
# AURA-IPO one-command start for macOS and Linux. Run: ./start.sh
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"
PY_SYS=""
for c in python3.12 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && [ "$("$c" -c 'import sys; print("%d.%d" % sys.version_info[:2])')" = "3.12" ]; then PY_SYS="$c"; break; fi
done
if [ ! -x .venv/bin/python ]; then
  [ -n "$PY_SYS" ] || { echo "Python 3.12 is required. Install it and run ./start.sh again."; exit 1; }
  echo "Creating a virtual environment in .venv ..."; "$PY_SYS" -m venv .venv
fi
PY="$ROOT/.venv/bin/python"
if [ ! -f .venv/.aura-installed ]; then
  echo "Installing dependencies (first run only, a few minutes) ..."
  "$PY" -m pip install --upgrade pip
  "$PY" -m pip install -r backend/requirements.lock
  "$PY" -m pip install -e backend --no-deps
  touch .venv/.aura-installed
fi
if [ ! -f web/out/index.html ]; then
  if command -v npm >/dev/null 2>&1; then echo "Building the web app ..."; (cd web && npm ci && npm run build)
  else echo "web/out is missing and Node.js is not installed; the API will run without the screens."; fi
fi
mkdir -p "$ROOT/.local_data/db"
export AURA_DATA_ROOT="${AURA_DATA_ROOT:-$ROOT/.local_data}"
export AURA_OPEN_DESK="${AURA_OPEN_DESK:-true}"
export AURA_DEMO_PASSWORD="${AURA_DEMO_PASSWORD:-aura-demo-2026}"
export PYTHONIOENCODING=utf-8
echo "Preparing the database ..."
(cd backend && "$PY" -m alembic upgrade head)
echo ""
echo "AURA-IPO is starting. Open http://127.0.0.1:${PORT:-8000} in your browser. Press Ctrl+C to stop."
exec "$PY" run.py
