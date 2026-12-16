# Itinera AI Travel Agent — Milestones 6.2, 6.3 and 6.4

## 1. Extract and open

Extract the ZIP to a working folder, then open PowerShell in that folder.

```powershell
cd .\Itinera_AI_Travel_Agent_Milestone6
```

## 2. Backend setup

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env`. Minimum local development values:

```env
ENVIRONMENT=development
AI_PROVIDER=gemini
GEMINI_API_KEY=your_gemini_key
JWT_SECRET=replace_with_a_random_secret_at_least_32_chars
DATA_ENCRYPTION_KEY=generate_a_fernet_key
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
DATABASE_URL=sqlite:///./travel_agent.db
DUFFEL_ACCESS_TOKEN=
DUFFEL_FLIGHTS_ENABLED=false
DUFFEL_STAYS_ENABLED=false
RAZORPAY_CHECKOUT_ENABLED=false
```

Generate a Fernet key:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Copy the generated value into `DATA_ENCRYPTION_KEY`. Do not commit `.env` or share your provider secrets.

Apply migrations and start the backend:

```powershell
alembic upgrade head
uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

API docs: http://127.0.0.1:8000/docs

## 3. React setup

Open a second PowerShell window:

```powershell
cd .\Itinera_AI_Travel_Agent_Milestone6\frontend\react
npm install
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

Open http://localhost:5173. Customer authentication uses an HttpOnly session cookie; React does not persist customer JWTs in localStorage. If you previously used a localStorage bearer token, sign in once again to establish the new cookie session.

## 4. Admin setup

Use the existing admin bootstrap workflow. Configure `ADMIN_EMAIL`, `ADMIN_PASSWORD_HASH`, and `ADMIN_JWT_SECRET` as documented in `README.md`. Open **Admin console** inside the React application and sign in with the separate administrator credentials. Customer credentials do not grant admin access.

## 5. Flight and hotel providers

The primary provider selection is Duffel Flights + Duffel Stays. See `PROVIDER_SETUP_DUFFEL_RAZORPAY.md` for account setup and sandbox steps.

Add your Duffel token:

```env
DUFFEL_ACCESS_TOKEN=your_duffel_test_token
DUFFEL_BASE_URL=https://api.duffel.com
DUFFEL_FLIGHTS_ENABLED=false
DUFFEL_STAYS_ENABLED=false
```

Duffel Stays requires product access. Confirm your Duffel organisation billing currency is INR if you want Itinera to accept INR checkout offers. The app rejects non-INR provider totals instead of silently converting or showing an inaccurate checkout total.

Keep booking flags false until test-mode search, offer/rate revalidation, booking creation, retrieval, cancellation and account-balance reconciliation pass. Booking creation debits the Duffel organisation balance; Razorpay customer payment is verified first. Ensure the Duffel balance is funded and the commercial model is approved before enabling bookings.

## 6. Razorpay test checkout

Configure `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, and `RAZORPAY_WEBHOOK_SECRET` using Razorpay test credentials. Register `/webhooks/razorpay` in the Razorpay dashboard and configure the same webhook secret in `.env`.

Only after the sandbox workflow is tested:

```env
RAZORPAY_CHECKOUT_ENABLED=true
DUFFEL_FLIGHTS_ENABLED=true
DUFFEL_STAYS_ENABLED=true
```

Do not enable production payment or provider booking flags until your account entitlements, provider balance, refund policies and live webhooks are verified. Never use production secrets in test environments.

## 7. Run tests and validation

```powershell
python -m compileall -q backend frontend migrations tests
python -m pytest -q tests/test_smoke.py tests/test_admin.py tests/test_milestone_62_64.py
python -m pytest -q tests/test_gemini.py
cd frontend\react
npm run build
```

PostgreSQL concurrency tests are opt-in. Set `TEST_POSTGRES_URL` to a disposable PostgreSQL database and run:

```powershell
cd ..\..
python -m pytest -q tests/test_postgres_concurrency.py
```

Do not point concurrency or migration downgrade tests at production data.

## 8. Docker deployment

After configuring production `.env` and TLS certificates:

```powershell
docker compose config
docker compose up -d --build
docker compose --profile edge up -d nginx
```

Check service health:

```powershell
docker compose ps
docker compose logs --tail 150 api worker beat react nginx
```

Set `BACKUP_PASSPHRASE_FILE` to a protected file, then run `scripts/backup_postgres.ps1` and `scripts/backup_travel_data.ps1`. Restore only in staging with the matching `restore_*.ps1` scripts. Review `SECURITY_ASSESSMENT_MILESTONE_6_4.md` and validate backup/restore on a disposable staging deployment before public release.
