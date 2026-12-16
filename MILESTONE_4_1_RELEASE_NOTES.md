# Itinera AI Travel Agent — Milestone 4.1 Reliability Hardening

## Changes in this release

- Payment fulfillment now uses an atomic database compare-and-set (`captured` → `fulfillment_processing`). Only the request that wins the update may call the travel provider. An interrupted/ambiguous fulfillment remains in a review state and is not blindly retried.
- Refund balance reservations lock the owning payment row with `SELECT ... FOR UPDATE` on PostgreSQL. A refund row in `requesting`/`pending` reserves that amount before the Razorpay call.
- Razorpay webhook events now track `pending`, `processing`, and `processed` state, attempts, last error, and processed timestamp. Unprocessed duplicate deliveries can re-enter processing; payment fulfillment itself remains protected by the atomic claim.
- Flight `reservation_created` is no longer presented as cancellation-eligible in the frontend. It is not equivalent to ticketed/confirmed status.
- Repeated checkout attempts with a local booking but no recorded payment now receive a safe reconciliation message instead of blindly creating another booking.
- Added Alembic migration `0005_payment_reliability`.

## Migration

Back up the database first, then run:

```powershell
alembic upgrade head
alembic check
```

Rollback (only if no newer migration depends on it):

```powershell
alembic downgrade 0004_commerce
```

## Important operational limitations

- PostgreSQL is required for effective row-level `FOR UPDATE` locking. SQLite ignores row locks; SQLite tests do not prove production concurrency safety.
- Provider booking calls are external side effects. The atomic claim prevents concurrent duplicate calls from the checkout/webhook race, but a process crash after sending a request and before persisting the provider response still requires provider-side reconciliation. Never automatically retry an ambiguous provider request.
- This release does not include a distributed durable worker/queue or a complete admin reconciliation dashboard. Deploy one before accepting real customer transactions.
- Refund requests reserve amounts transactionally on PostgreSQL. Provider-side refund outcomes that are ambiguous must be reconciled against Razorpay before retrying.
- Run PostgreSQL concurrency tests and provider sandbox end-to-end tests before enabling booking flags or live payments.
