#!/usr/bin/env bash
set -euo pipefail
python -m compileall -q backend frontend migrations tests
python -m pytest -q tests/test_smoke.py tests/test_admin.py tests/test_milestone_62_64.py
(
  cd frontend/react
  npm install
  npm run build
)
DB="${TMPDIR:-/tmp}/itinera-m64-$$.db"
export DATABASE_URL="sqlite:///$DB"
trap 'rm -f "$DB"' EXIT
alembic upgrade head
alembic downgrade -1
alembic upgrade head
printf 'Validation completed. Live provider, PostgreSQL, browser/mobile and backup-restore checks remain separate release gates.\n'
