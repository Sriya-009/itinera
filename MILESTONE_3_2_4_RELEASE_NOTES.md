# Itinera AI Travel Agent — Combined Milestone 3.2 + 4

## Baseline

Built from `Itinera_AI_Travel_Agent_Milestone3_1.zip`. Existing Streamlit + FastAPI + SQLAlchemy + Alembic + LangGraph + FAISS + Amadeus search + Open-Meteo features are retained.

## Changed files

- `.env.example` — routing, provider booking flags, Razorpay and PII encryption configuration.
- `README.md` — complete setup, provider prerequisites, booking/payment lifecycle and limitations.
- `requirements.txt` — adds `cryptography` for Fernet PII encryption.
- `backend/config.py` — booking, payment, encryption and routing configuration.
- `backend/security.py` — Fernet encryption/decryption helpers for passenger and hotel guest PII.
- `backend/models.py` — booking, passenger, payment, refund, webhook, status-history and notification models.
- `backend/services.py` — provider offers retain original provider payload; configurable routing timeout/fallback; richer hotel offer metadata.
- `backend/main.py` — booking/payment/refund/webhook APIs, budget breakdown, itinerary-booking links, AI itinerary modification, notification APIs, flight order refresh and ownership checks.
- `frontend/app.py` — flight/hotel checkout UI, Razorpay Checkout component, bookings, payment, refund and notification pages, activity-to-booking linking, separated budget cards.
- `tests/test_smoke.py` — additional commerce, security, signature, budget, route fallback, booking lifecycle and webhook idempotency tests.

## New files

- `backend/commerce.py` — Amadeus booking/repricing and Razorpay order/payment/refund adapters. Provider errors fail closed; no synthetic booking/payment success is generated.
- `migrations/versions/0004_commerce.py` — explicit Alembic migration for booking, passenger, payment, refund, webhook, status-history and notification tables.

## Important provider behavior

- Flight search results are repriced by Amadeus before checkout. The provider order is only stored as `reservation_created`; the app does not claim a ticket has been issued. Production ticket issuance requires the correct Amadeus production entitlement and consolidator/ticketing agreement.
- Hotel booking is disabled by default and only supports an approved Amadeus agency-account/travel-agent billing arrangement. It never requests or stores card numbers/CVV. Hotel cancellation is disabled until a provider-confirmed cancellation path is configured.
- Razorpay Checkout callback signatures are verified server-side and then the payment is fetched from Razorpay to confirm captured status, amount and currency. Webhooks use the raw request body and are deduplicated by event ID.
- A definite provider rejection after payment capture triggers a refund request. Ambiguous provider timeout/5xx outcomes are held for reconciliation rather than blindly retrying/refunding and risking duplicate reservations.
- Passenger and guest PII is Fernet-encrypted before database persistence. `DATA_ENCRYPTION_KEY` must be backed up securely and retained; losing it makes those records unreadable.
- Notifications are in-app. Email/SMS notifications and durable background job processing are not included.

## Migration

Back up the database, then run `alembic upgrade head`. The new revision is `0004_commerce`. Downgrading to `0003_user_preferences` drops the new commerce tables; do not downgrade production without a verified backup.

## Verification in this build environment

- Python compilation: passed.
- Automated tests: 41 passed.
- Alembic upgrade to head: passed.
- Alembic downgrade to `0003_user_preferences`: passed on a disposable SQLite database.
- Alembic upgrade to head after downgrade: passed.
- `alembic check`: no schema drift detected.
- Provider and payment HTTP calls are mocked in tests. Live Amadeus/Razorpay sandbox credentials were not available, and Streamlit/LangGraph/FAISS were not installed in this build environment; those runtime paths still require local testing.
