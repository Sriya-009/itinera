# Itinera AI Travel Agent — Milestone 5 Deployment & Operations

## Architecture

- Streamlit UI: `frontend/app.py` (port 8501)
- FastAPI API: `backend.main:app` (port 8000)
- PostgreSQL: durable application database
- Redis: shared rate-limit storage and Celery broker/result backend
- Celery worker + Celery Beat: operational background tasks, lease recovery, heartbeats and alert scans
- Database `operational_jobs` table: durable outbox rows; Redis is the dispatch/broker layer

The Docker Compose stack is a reference deployment. Put a TLS reverse proxy/load balancer in front of Streamlit and FastAPI, restrict database/Redis ports to the private network, and use a managed secret store in hosted environments.

## Local Docker deployment

1. Copy `.env.example` to `.env` and replace every placeholder.
2. Set a strong `POSTGRES_PASSWORD`, `JWT_SECRET`, `DATA_ENCRYPTION_KEY`, explicit `CORS_ORIGINS`, and `TRUSTED_HOSTS`.
3. Keep `RAZORPAY_CHECKOUT_ENABLED=false`, `AMADEUS_BOOKING_ENABLED=false`, and `HOTEL_BOOKING_ENABLED=false`.
4. Provision the fixed admin account with `python -m backend.admin_setup` on the host. The command writes an Argon2id password hash and a separate signing secret to the private `.env`; do not commit or log this file. Ensure the resulting `ADMIN_EMAIL`, `ADMIN_PASSWORD_HASH`, `ADMIN_JWT_SECRET`, and `ADMIN_BOOTSTRAP_ENABLED=true` values are passed to the API container.
5. Run:

```bash
docker compose build
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose up -d api streamlit worker beat
docker compose ps
```

Readiness endpoint: `GET /health/ready`. It checks PostgreSQL, Redis, at least one worker heartbeat and the Beat scheduler heartbeat; expect 503 until all four are healthy. Liveness endpoint: `GET /health`. Admin runtime status is available from `GET /admin/system/health` and `GET /admin/operations/summary` after separate admin authentication.

## Windows / local development

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env and point DATABASE_URL/REDIS_URL at disposable local services.
alembic upgrade head
python -m compileall -q backend frontend migrations tests
python -m pytest -q
```

Provision or rotate admin credentials with `python -m backend.admin_setup` (use `--rotate` to replace an existing password and admin signing secret). This updates `.env`; restart the API after setup.

Start API: `uvicorn backend.main:app --host 0.0.0.0 --port 8000`
Start Streamlit: `streamlit run frontend/app.py --server.address 0.0.0.0 --server.port 8501`
Start worker: `celery -A backend.celery_app.celery_app worker --loglevel=INFO --concurrency=2`
Start scheduler: `celery -A backend.celery_app.celery_app beat --loglevel=INFO`

## Migrations

Always back up first. Apply with `alembic upgrade head`. Migration `0008_admin_dashboard` follows `0007_production_operations` and adds revocable admin sessions plus user-linked flight/hotel search-history tables. It leaves existing records intact; search history starts at this migration and is not backfilled. Validate on a staging clone before production. Do not use `Base.metadata.create_all()` to migrate deployed data.

## Admin operations

The fixed admin identity is `chapasriya08@gmail.com`. Configure it with `python -m backend.admin_setup`; customer registration and the legacy `ITINERA_ADMIN_EMAILS` setting do not grant admin access. Every admin API operation requires a separate short-lived, revocable admin bearer token. Available endpoints include:

- `POST /admin/auth/login`, `GET /admin/auth/me`, `POST /admin/auth/logout`
- `GET /admin/dashboard/overview`
- `GET /admin/users` and `GET /admin/users/{user_id}`
- `GET /admin/flights/search-history` and `GET /admin/hotels/search-history`
- `GET /admin/bookings?kind=draft|flight|hotel`
- `GET /admin/payments` and `GET /admin/refunds/records` (read-only monitoring)
- `GET /admin/system/health`
- `GET /admin/operations/summary`
- `POST /admin/operations/recover-webhooks`
- `GET /admin/payments/reconciliation`
- `GET /admin/bookings/reconciliation`
- `POST /admin/bookings/flight/{booking_id}/provider-lookup` (read-only provider lookup)
- `GET /admin/refunds` and `POST /admin/refunds/{refund_id}/retry`

The provider lookup is read-only. Ambiguous provider requests must be investigated; this release does not automatically resubmit bookings. Worker and Beat runtime status is reported from Redis TTL heartbeats. A scheduler heartbeat is only refreshed when the periodic Beat task is delivered and executed by a live worker.

## Webhook lease safety

Webhook claims use a random lease token (fencing token), heartbeat renewal and conditional completion. A stale handler whose token no longer owns the event cannot mark it processed. Celery Beat moves abandoned expired leases to a retryable failed state. A provider redelivery or an administrator must initiate the next processing attempt; the worker does not fabricate a successful financial outcome.

## Encryption-key backup and recovery

`DATA_ENCRYPTION_KEY` protects passenger and guest PII. Generate a key with:

```powershell
python scripts_generate_encryption_key.py
```

Store it in a managed secret manager or offline encrypted vault. Keep at least two access-controlled backups in separate failure domains. Record the key version and backup date. Test restoration against a database backup in an isolated environment. Never rotate or replace the key without a migration/reencryption plan: old encrypted values become unreadable if the original key is lost. Do not commit `.env`, keys, database dumps or secrets to Git.

## PostgreSQL concurrency tests

Use a dedicated disposable database with the full schema and never point the test URL at production:

```powershell
$env:TEST_POSTGRES_URL="postgresql+psycopg://USER:PASSWORD@HOST:5432/itinera_test"
python -m pytest -q tests/test_postgres_concurrency.py
```

This suite exercises compare-and-set payment claiming, webhook lease ownership, and serialized refund balance reservations. A passing test run is evidence for those tested cases only, not a certification of all concurrency paths.

## Sandbox validation

- Razorpay: use test credentials and a configured webhook endpoint; verify order creation, signature verification, captured/failed webhooks, partial refunds and retry idempotency. This repository does not claim an external sandbox run unless the operator runs it and records the provider event/order IDs.
- Amadeus: use the test API credentials and confirm the account has Flight Create Orders / Hotel Booking entitlement. Test search, repricing, booking, provider retrieval and cancellation only where the supplier supports it.
- Keep all booking/payment switches false until these tests, operational review and incident/recovery drills are complete.

## Operational backups and monitoring

- Enable managed PostgreSQL point-in-time recovery and scheduled encrypted backups; test restores regularly.
- Back up private user-document storage and encryption keys separately.
- Export application logs to a centralized log service. Request logs include request IDs, status and duration; never log payment secrets, tokens, passenger PII or full webhook bodies.
- Alert on `/health/ready` degradation, webhook failed/expired leases, pending/failed refunds, provider-review payments, job backlog and elevated 5xx rates.
- Define on-call ownership, provider escalation contacts, refund handling SLAs and a written disaster recovery runbook.

## Mobile and end-to-end checks

Test Streamlit on actual Android/iOS devices and desktop browsers through the public HTTPS hostname. Verify login, trip creation/editing, document upload/RAG, flight/hotel search, notifications, booking history and admin-only routes. Ensure admin routes return 403 for ordinary users and all user-owned resources enforce ownership filters.

## Production launch gates

- [ ] PostgreSQL concurrency tests pass against the production PostgreSQL major version.
- [ ] Razorpay test-mode end-to-end and webhook tests pass.
- [ ] Amadeus sandbox booking/retrieval/cancellation behavior is verified for the account's entitlements.
- [ ] Database, document store and encryption key restore drills pass.
- [ ] TLS, DNS, CORS, trusted hosts, secrets and admin allowlist are reviewed.
- [ ] Alerts, runbooks, refund support and provider escalation are staffed.
- [ ] Live switches are enabled only through a documented change approval after all prior gates.

**Do not treat automated tests or this Compose example as production certification.** A real hosted deployment, provider sandbox transactions, backup restore and operational acceptance remain environment-specific tasks.


## Milestone 5.1 runtime verification

After starting the stack, run:

```powershell
docker compose ps
docker compose logs --tail=200 api worker beat
docker compose exec redis redis-cli -n 1 scan 0 MATCH "itinera:health:*"
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/health/ready
```

`/health/ready` intentionally returns HTTP 503 until PostgreSQL, Redis, a worker heartbeat and a Beat heartbeat are all present. Restart testing: `docker compose restart worker`, wait for its heartbeat to return, then repeat for `beat`. Stop Redis briefly in staging and verify health degrades; restart Redis and confirm services recover. Do not run destructive outage tests on production.

### TLS edge proxy

The API and Streamlit ports bind to `127.0.0.1` by default. For the optional Nginx TLS edge, place trusted `fullchain.pem` and `privkey.pem` files in `deploy/nginx/certs/`, configure your domain and DNS, and then run `docker compose --profile edge up -d nginx`. The included Nginx server block uses a catch-all server name; review and set your actual hostname, certificate paths, security headers, rate limits and upload limits before public exposure. Keep PostgreSQL and Redis private. For a hosted production environment, prefer managed secrets and private managed database/cache networking.

### Alert delivery

Set `ALERT_WEBHOOK_URL` to an HTTPS endpoint you control. It receives JSON with `source`, `key`, `title`, `details` and `timestamp`. The periodic scan reports failed webhooks, expired leases, failed/review payments, failed/manual-review refunds, flight/hotel provider-review records and operational-job backlog. Alerts are deduplicated in Redis for `ALERT_DEDUPE_SECONDS`. The app logs a warning when no receiver is configured. Test using a staging receiver and verify its authentication, retention and incident routing; no receiver is bundled.

### Encrypted PostgreSQL backup and restore

Install GnuPG. Create a passphrase file outside the repository and restrict filesystem access to the operator/service account. Set `BACKUP_PASSPHRASE_FILE` to that file. Bash: `scripts/backup_postgres.sh`; PowerShell: `./scripts/backup_postgres.ps1`. The scripts produce GPG AES-256 encrypted custom-format `pg_dump` files under `backups/`. Restore is destructive and requires typing `RESTORE`: Bash `scripts/restore_postgres.sh <backup-file>`; PowerShell `./scripts/restore_postgres.ps1 -Backup <backup-file>`. Restore only into a disposable/staging database first, verify row counts and application behavior, and keep encryption-key backups separately. Do not store the backup passphrase or encryption key beside the backup.

**Important:** The PowerShell and Bash scripts are provided but a real database backup/restore was not run in the build environment. Validate them with your exact Docker Desktop and GnuPG versions before relying on them.
