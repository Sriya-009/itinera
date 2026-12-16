# Itinera AI Travel Agent — Milestone 4.2

## Implemented in this release

- Payment verification and `payment.captured` webhook use conditional database state transitions. They cannot reset `fulfillment_processing` or later states to `captured`.
- Provider fulfillment remains protected by the existing atomic `captured` -> `fulfillment_processing` compare-and-set. Ambiguous Amadeus outcomes are held for reconciliation and are never automatically resubmitted.
- Razorpay webhook events use an atomic claim with a five-minute processing lease. Concurrent deliveries cannot claim an unexpired event; failed or expired events can be reclaimed. Payload hash mismatches for a reused event ID are rejected.
- Webhook failures are recorded with `failed`, `last_error`, and cleared lease. Duplicate refund notifications are suppressed when the refund is already processed.
- Refunds accept a client-generated `request_key`. Replays of the same key return the original refund; separate keys permit two partial refunds of the same amount. Cumulative reserved/processed refunds are checked while locking the payment row (PostgreSQL).
- Admin payment reconciliation and refund queue endpoints are protected by the `ITINERA_ADMIN_EMAILS` allowlist. An admin retry reuses the original refund idempotency key and is restricted to unresolved refunds without a provider refund ID.
- Migration `0006_transaction_recovery` adds webhook leases and stable refund request keys, preserving earlier migrations and backfilling legacy refund keys.
- Added an opt-in PostgreSQL compare-and-set concurrency test. It is skipped unless `TEST_POSTGRES_URL` points to a disposable PostgreSQL database.

## Important limitations — not production-certified

- A durable external job queue/worker is not included. Webhook retries occur on redelivery or after the lease expires and a delivery is retried; an operator must monitor the failed queue.
- Admin booking reconciliation is currently a read-only queue for ambiguous payment/booking states. It does not automatically query Amadeus or retry provider orders. A timeout after Amadeus accepted a create request remains `provider_review_required`; do not retry without checking the provider directly.
- Razorpay order creation recovery after a network timeout is not fully automated. Do not create a second order or booking when the outcome is unknown; reconcile using Razorpay Dashboard/API and local booking/payment records.
- The admin refund retry endpoint is intentionally conservative. If Razorpay has already returned a refund ID, use webhook/status reconciliation rather than retrying.
- PostgreSQL row-locking and concurrent refund/webhook tests require a real PostgreSQL test database. SQLite does not validate those guarantees.
- Razorpay and Amadeus sandbox E2E tests were not run in this environment because provider credentials, webhook configuration, and booking entitlements were not supplied. No provider success was simulated as a real sandbox transaction.
- Keep `AMADEUS_BOOKING_ENABLED=false` and `HOTEL_BOOKING_ENABLED=false` until the required Amadeus booking entitlements and sandbox tests are verified. Use Razorpay TEST credentials only during integration testing; do not enable live customer payments yet.

## Migration and execution (Windows PowerShell)

```powershell
cd Itinera_AI_Travel_Agent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Configure DATABASE_URL, JWT_SECRET, DATA_ENCRYPTION_KEY and TEST credentials in .env
alembic upgrade head
python -m pytest -q
python -m compileall -q backend frontend migrations tests
```

For actual PostgreSQL concurrency validation, set `TEST_POSTGRES_URL` to a dedicated disposable PostgreSQL database and run:

```powershell
$env:TEST_POSTGRES_URL = "postgresql+psycopg://USER:PASSWORD@HOST:5432/itinera_test"
python -m pytest -q tests/test_postgres_concurrency.py
```

Configure `ITINERA_ADMIN_EMAILS` as a comma-separated list of trusted admin account emails. Leave it empty to disable payment administration endpoints.

## Verification performed for this package

- Python compilation: passed.
- Local automated tests: **46 passed, 1 skipped**. The skipped test is the PostgreSQL-only concurrency check because `TEST_POSTGRES_URL` was not configured.
- Alembic SQLite upgrade -> downgrade -> upgrade: passed.
- Alembic schema drift check on SQLite: passed.
- Provider sandbox transactions: not run.
