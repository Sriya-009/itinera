# Itinera Milestone 6.1 — Windows PowerShell setup

## Option A: Docker Compose (recommended for the full stack)

1. Install Docker Desktop and start it.
2. Open PowerShell in this extracted project directory.
3. Create your local environment file:

```powershell
Copy-Item .env.example .env
notepad .env
```

4. Set at minimum a strong unique `POSTGRES_PASSWORD` and `JWT_SECRET`. Add `GEMINI_API_KEY` for Gemini, `SERPAPI_API_KEY` for flight search, and `FX_PORT_API_KEY` for hotel search. Keep booking/payment switches disabled; this release's flight and hotel integrations are search-only.
5. Set `ADMIN_EMAIL` to your intended admin email, then provision the separate admin login:

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m backend.admin_setup --email admin@your-domain.example
```

6. Start the containers:

```powershell
docker compose up --build -d
docker compose ps
docker compose logs -f api
```

7. Open the application through your configured Nginx edge profile when enabled. For local development, use the direct React/Vite and API steps below.

## Option B: Local development

### Backend terminal

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
notepad .env
alembic upgrade head
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

### React terminal

```powershell
cd frontend\react
npm install
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

Open `http://localhost:5173`; API docs are at `http://localhost:8000/docs`.

## Protecting uploaded documents and FAISS indexes

The API uses the persistent Docker volumes `itinera_user_documents` and `itinera_user_indexes`. Back up both as well as PostgreSQL:

```powershell
.\scripts\backup_travel_data.ps1
```

Restore both volumes from archives (this replaces their contents):

```powershell
.\scripts\restore_travel_data.ps1 -DocumentsArchive .\backups\itinera_user_documents-YYYYMMDD-HHMMSS.tar.gz -IndexesArchive .\backups\itinera_user_indexes-YYYYMMDD-HHMMSS.tar.gz
```

Do not commit `.env`, private documents, FAISS indexes, database files, or backup archives. `.dockerignore` excludes these from the root Docker build context.
