#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
.venv/bin/python -m alembic upgrade head
exec .venv/bin/python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
