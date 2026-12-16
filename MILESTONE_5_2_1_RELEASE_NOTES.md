# Itinera AI Travel Agent — Milestone 5.2.1

## Scope
A focused routing correction and staging-test improvement release based on Milestone 5.2. The existing application architecture, features, provider adapters and database schema are preserved.

## Changes
- Added `notifications` to the Nginx FastAPI root-route namespace matcher so `/notifications` and `/notifications/{notification_id}/read` reach FastAPI instead of Streamlit.
- Added a regression test that extracts the configured Nginx namespace group and verifies all expected FastAPI namespaces are present.
- Added an API test confirming unauthenticated `GET /notifications` returns HTTP 401.
- Updated both staging scripts to start the Nginx edge service using the `edge` Compose profile.
- Updated both staging scripts to verify unauthenticated `GET /notifications` returns HTTP 401 through the HTTPS edge proxy.
- Updated API version reporting to `5.2.1`.

## Database and architecture
- No database migration or schema change.
- No changes to Streamlit, FastAPI, LangGraph, RAG, PostgreSQL, Redis, Celery, Amadeus or Razorpay architecture.

## Validation performed
- Python compilation: passed.
- Automated test suite: **54 passed, 3 skipped**. The three skipped tests require a PostgreSQL test server and remain staging gates.
- Bash syntax checks for staging and backup/restore scripts: passed.

## Still required on the user's Windows staging environment
- Configure `.env` and provide TLS files at `deploy/nginx/certs/fullchain.pem` and `deploy/nginx/certs/privkey.pem` before running the staging script.
- Run Docker Compose and confirm container health.
- Complete PostgreSQL concurrency, worker/Beat restart recovery, real alert delivery, browser WebSocket, signed Razorpay webhook, Razorpay payment/refund sandbox, Amadeus sandbox, and encrypted backup/restore tests.

## Staging execution
Run from the project root in PowerShell:

```powershell
Copy-Item .env.example .env
# Edit .env and place trusted TLS certificates in deploy/nginx/certs/
.\scripts\verify_staging.ps1
```

The script builds (unless `-SkipBuild` is supplied), starts PostgreSQL and Redis, applies migrations, starts API/Streamlit/worker/Beat, starts Nginx, waits for readiness, and checks webhook, notifications, docs and Streamlit routes.

## Safety
Keep `RAZORPAY_CHECKOUT_ENABLED=false`, `AMADEUS_BOOKING_ENABLED=false`, and `HOTEL_BOOKING_ENABLED=false` until their respective staging and provider sandbox tests have passed. This release is not production certification.

## Milestone 5.2.2 — Provider search migration

- Replaced Amadeus Self-Service flight search with Duffel Flights API test-mode adapter.
- Replaced Amadeus Self-Service hotel search with Hotelbeds Hotels evaluation API adapter.
- Added Hotelbeds city-to-hotel-ID mapping configuration; no sample IDs are represented as valid inventory.
- Updated LangGraph tools, FastAPI search response source labels, capability reporting and Streamlit search pages.
- Streamlit can save provider search results as local booking drafts; it does not create reservations.
- Provider order creation, payment, cancellation, and refund remain disabled. Razorpay credentials are not required.
- No database migration.
- Verification: Python compileall passed; pytest: 57 passed, 3 skipped.
- External provider calls were not executed because no user credentials were supplied.
