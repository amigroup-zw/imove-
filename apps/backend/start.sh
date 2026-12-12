#!/bin/sh
# imove backend entrypoint: run migrations, then the API and the worker together.
# This is a modular monolith — one deployable unit runs both processes.
set -e

# Apply migrations (idempotent). The app also bootstraps the schema at startup.
python -m alembic upgrade head || echo "[imove] migration skipped (will bootstrap at startup)"

echo "[imove] starting API on port ${PORT:-8000}"
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" &
API_PID=$!

echo "[imove] starting worker"
python -m app.worker &
WORKER_PID=$!

# Wait for either process to exit; then terminate the other.
trap 'kill $API_PID $WORKER_PID 2>/dev/null || true' TERM INT
wait -n $API_PID $WORKER_PID
