@echo off
cd /d %~dp0
.venv\Scripts\python.exe -m alembic upgrade head
if errorlevel 1 (
  echo Database migration failed. Backend was not started.
  pause
  exit /b 1
)
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
pause
