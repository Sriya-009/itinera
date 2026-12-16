# Itinera AI Travel Agent — Milestone 5.1

## Purpose

Production-readiness and operational verification hardening on top of Milestone 5. Existing Streamlit, FastAPI, LangGraph, RAG, Amadeus search/booking adapters, Razorpay flows and migrations are preserved.

## Changes

### Runtime health
- Added Redis TTL heartbeats for Celery worker instances and the Beat scheduler's periodic dispatch path.
- `/health/ready` now checks PostgreSQL, Redis, at least one live worker heartbeat and the Beat heartbeat. It returns 503 when any required dependency is unavailable.
- `/admin/operations/summary` now includes worker and Beat runtime state.
- Docker Compose adds worker and Beat health checks.

### Alerts
- Added periodic operational alert scan for failed webhooks, expired webhook leases, failed/review payments, failed/manual-review refunds, provider-review bookings and operational-job backlog.
- Alerts are delivered to `ALERT_WEBHOOK_URL` as a small JSON summary, deduplicated in Redis, and deliberately exclude customer PII, credentials, access tokens and raw provider payloads.
- Alert delivery is not considered verified until an operator configures and tests a real receiver.

### Webhook replay hardening
- The unsigned `X-Razorpay-Event-Id` header is no longer trusted as the deduplication identity.
- A canonical hash of the signature-verified webhook body is used as the event identity and payload comparison value. Payment/refund state transitions remain independently conditional/idempotent.

### Deployment security and recovery
- API and Streamlit host ports bind to loopback by default; PostgreSQL and Redis remain private to the Compose network.
- Added an optional `edge` Nginx profile for TLS termination. Supply trusted certificate files before enabling it.
- Added encrypted PostgreSQL backup/restore scripts for Bash and PowerShell. GnuPG passphrase file must be protected outside the repository.
- Removed the duplicate `ITINERA_ADMIN_EMAILS` entry from `.env.example`.

## Environment additions

- `WORKER_HEARTBEAT_TTL_SECONDS` (default 90)
- `BEAT_HEARTBEAT_TTL_SECONDS` (default 90)
- `ALERT_WEBHOOK_URL` (empty disables outbound alert delivery)
- `ALERT_DEDUPE_SECONDS` (default 900)
- `OPS_BACKLOG_ALERT_THRESHOLD` (default 25)

## Local checks performed for this package

- Python compilation: passed.
- Automated tests: 50 passed, 3 skipped.
- SQLite migration upgrade → downgrade → upgrade: passed.
- Alembic schema drift check: no new operations detected.
- Docker Compose YAML parse: passed.

## Not verified here

- Docker engine/Compose runtime was unavailable in the build environment.
- Celery/Redis process runtime was not started here.
- PostgreSQL-only concurrency tests remain skipped without a dedicated PostgreSQL server.
- No external alert receiver was configured or called.
- No hosted TLS deployment, real backup/restore drill, Razorpay sandbox transaction or Amadeus sandbox booking was executed.

## Safety

Keep `RAZORPAY_CHECKOUT_ENABLED=false`, `AMADEUS_BOOKING_ENABLED=false` and `HOTEL_BOOKING_ENABLED=false` until the operator has completed staging, PostgreSQL concurrency, provider sandbox, alert delivery and restore drills. This release is not a production certification.
