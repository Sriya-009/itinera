# Milestone 5 — Production Deployment & Operations

## Included in this release

- Preserved the Streamlit + FastAPI + LangGraph + RAG + Amadeus + Razorpay architecture.
- Added webhook lease heartbeats and random fencing tokens. A stale handler cannot finalize an event after its lease ownership changes.
- Added Celery + Redis worker/Beat configuration and a database-backed `operational_jobs` outbox with retryable dispatch and abandoned-dispatch recovery.
- Added scheduled expired-webhook-lease recovery and an admin-triggered recovery job.
- Added admin operations summary, booking reconciliation queue and read-only Amadeus flight-order lookup. Ambiguous booking requests are never automatically resubmitted.
- Added request IDs and structured HTTP request/error logs.
- Added `/health/ready` checks for database and Redis.
- Added PostgreSQL/Redis/API/Streamlit/worker/Beat Docker Compose reference stack.
- Added encryption-key generation and backup/recovery instructions, production deployment guide and launch checklist.
- Added PostgreSQL concurrency integration tests for payment compare-and-set, webhook claim ownership and competing partial refund reservations.
- Added `0007_production_operations` migration.
- Removed generated pytest cache from release contents.

## Safety defaults

`RAZORPAY_CHECKOUT_ENABLED=false`, `AMADEUS_BOOKING_ENABLED=false`, and `HOTEL_BOOKING_ENABLED=false` remain the default. No live booking/payment switch is enabled by this release. Provider sandbox validation must be performed with the operator's own credentials and provider account.

## Verification in this build environment

- Python compilation: passed.
- Automated suite: 47 passed, 3 skipped.
- Skipped tests: PostgreSQL-only concurrency integration tests; no disposable PostgreSQL URL was configured.
- Alembic upgrade to head, downgrade one revision, upgrade to head: passed on SQLite.
- Alembic schema drift check: no new upgrade operations detected on SQLite.
- ZIP integrity: verified after packaging.

Celery was added to runtime requirements, but could not be installed or executed in this isolated build environment because package-index network access was unavailable. Docker Compose services and real Redis/Celery worker behavior therefore remain to be verified in the deployment environment.

## Not production-certified

- No hosted deployment was performed.
- No PostgreSQL server was available; PostgreSQL concurrency tests were not executed.
- No Razorpay or Amadeus sandbox transaction was performed.
- Celery/Redis runtime and broker outage recovery need deployment verification.
- Provider reconciliation is read-only for flight order lookup; automatic provider booking recovery is intentionally not implemented.
- Backup restore, key recovery, alert delivery and real mobile-device tests remain operator-run launch gates.
