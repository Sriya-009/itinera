# PowerShell setup — Milestones 6.5–6.8

```powershell
# From the extracted project root
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Set these values in `.env` (do not paste keys into source files):

```env
AI_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_key
SERPAPI_API_KEY=your_serpapi_key
FX_PORT_API_KEY=your_fx_port_key
```

Apply migrations and start FastAPI:

```powershell
alembic upgrade head
.\run_backend.bat
```

In a second PowerShell window:

```powershell
cd frontend\react
npm install
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

Open `http://localhost:5173`.

## Important provider boundary

- SerpApi is flight search with seller links, not ticket issuance.
- FX-Port is hotel discovery, not a confirmed room reservation.
- Package totals combine live search prices where supplied with labelled food/activity estimates.
- The app does not collect payment or claim a reservation for these search-only results.

## Checks

```powershell
python -m compileall -q backend migrations tests
python -m pytest -q tests/test_milestone_65_68.py
python -m pytest -q tests/test_milestone_62_64.py
python -m pytest -q tests/test_admin.py
cd frontend\react
npm run build
```

For production, use PostgreSQL, Redis, HTTPS, strong secrets, backup/restore drills, and the separate provider sandbox validation process. SQLite success does not prove PostgreSQL concurrency.
