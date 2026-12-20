#!/bin/sh
# Bring the database to the latest schema, then serve the API and the web screens on $PORT.
set -e
cd /app/backend
python -m alembic upgrade head
cd /app
exec python run.py
