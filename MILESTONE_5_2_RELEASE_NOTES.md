# Itinera AI Travel Agent — Milestone 5.2

## Purpose
Focused deployment routing and final staging hardening on top of Milestone 5.1. Existing Streamlit, FastAPI, LangGraph, RAG, Amadeus, Razorpay, PostgreSQL, Redis, Celery and migration architecture is preserved.

## Changes
- Fixed Nginx routing for FastAPI root-level route namespaces, including `/webhooks/razorpay`, `/auth/*`, `/health/*`, `/travel/*`, `/admin/*`, `/payments/*`, `/refunds` and booking routes.
- API proxying preserves the original URI and forwards host, client IP, HTTPS scheme and request ID.
- Retained `/api/*` as a backward-compatible prefix-stripping alias.
- Preserved Streamlit as the default `/` route, including HTTP/1.1 upgrade headers and long read timeout for Streamlit WebSockets.
- Added an Nginx API proxy include and mounted it through Docker Compose.
- Extended operational alerts to include missing worker/Beat heartbeats and Redis Celery queue depth.
- Added Windows and Bash staging verification scripts to start Compose services, apply migrations, wait for readiness, and validate HTTPS API/webhook/docs/UI routes.
- Updated API health version to 5.2.0.

## Database
No schema changes; no new Alembic migration is required.

## Validation performed in the build environment
- Automated regression suite: 52 passed, 3 skipped (the three PostgreSQL concurrency tests require a PostgreSQL test server).
- Python compilation: passed.
- SQLite migration upgrade → downgrade → upgrade: passed; Alembic check reported no schema drift.
- Docker Compose YAML parse and shell script syntax: passed.
- Nginx syntax test with temporary local certificates: passed.
- HTTPS reverse-proxy harness with test upstreams: FastAPI webhook/health/docs routes, Streamlit root route and Streamlit WebSocket upgrade passed.

## Not performed in this build environment
- Docker engine / actual Compose startup and container health verification.
- Actual Docker Compose startup and `nginx -t` against the deployed container stack.
- Actual Streamlit browser WebSocket session.
- PostgreSQL-only concurrency tests.
- Signed Razorpay webhook delivery and Razorpay/Amadeus sandbox transactions.
- External alert receiver delivery, worker/Beat restart recovery, or actual encrypted backup/restore drill.

## Staging execution
1. Configure `.env` and trusted TLS certificates. Keep live payment and booking switches false.
2. Run `scripts/verify_staging.ps1` on Windows or `scripts/verify_staging.sh` on Linux/macOS.
3. Inspect `docker compose ps` and `docker compose logs -f api worker beat nginx`.
4. Complete PostgreSQL concurrency tests and signed provider sandbox workflows separately.

## Safety
Do not enable real customer payments or bookings based solely on local tests. This release is a development/staging hardening release, not production certification.
