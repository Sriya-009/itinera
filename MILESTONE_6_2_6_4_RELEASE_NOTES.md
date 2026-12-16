# Itinera Milestones 6.2, 6.3 and 6.4

## Milestone 6.2 — React application completion

- React itinerary workspace now includes inline activity create/edit/delete, day-specific regeneration, natural-language AI edits, PDF export and sharing.
- React includes a separate admin login and operations dashboard using the existing admin API, separate from customer authentication.
- Customer React sessions use HttpOnly cookies with a readable double-submit CSRF token; legacy bearer-token API access remains available for existing clients. React does not persist customer JWTs in localStorage.
- Customer UI includes booking/payment/refund history, cancellation requests, document upload/indexing, and budget views.
- Gemini/LangGraph and FAISS implementation remain in place; automated provider integration tests are available, but live Gemini requests still require a configured API key and installed `langchain-google-genai`.
- Responsive styles cover the workspace, sidebar, assistant, forms, booking panels and admin screens. Browser-level visual verification is still required.

## Milestone 6.3 — Provider booking

- Primary provider selected: Duffel Flights and Duffel Stays.
- Flight offer requests and latest-offer retrieval are implemented.
- Stay search, fetch-all-rates and quote creation are implemented.
- Checkout revalidates the selected offer/rate before creating a Razorpay order and re-fetches/re-quotes once more after verified capture immediately before provider order creation; a changed price triggers refund compensation instead of booking.
- After verified payment capture, provider order/booking creation is submitted using Duffel organisation balance.
- Provider retrieval and cancellation flows are implemented. Flight cancellation is a two-step quote → explicit customer confirmation workflow (migration 0010 persists the pending quote).
- Search-only SerpApi and FX-Port results are kept distinct from bookable provider offers.
- Provider flags remain disabled by default. Duffel test/live credentials, Stays product access and sufficient account balance are required.

## Milestone 6.4 — Payments and production

- Razorpay order creation, server-side checkout signature verification, server-side payment fetch, signature-verified webhook processing, durable webhook leases and duplicate event handling are retained.
- Booking fulfillment uses a database compare-and-set claim and avoids blind retries after ambiguous provider responses.
- Refund reservation and admin retry/reconciliation workflows are retained and surfaced in React.
- PostgreSQL concurrency tests remain opt-in via `TEST_POSTGRES_URL`; they must be run against a disposable PostgreSQL database before production.
- Backup/restore scripts encrypt PostgreSQL dumps and both uploaded travel-document/FAISS volumes with GnuPG AES-256.
- Production configuration checks require Redis rate limiting, strong secrets, explicit CORS/trusted hosts, admin credentials and data encryption.

## Verification boundary

Local syntax, isolated unit/API tests and SQLite migration tests can be run in this environment. A full Vite production build could not be run because package installation could not reach the npm registry. Live Gemini, Duffel and Razorpay calls, Duffel Stays product access, actual ticket/booking confirmations, funded provider balance, real PostgreSQL concurrency and a production security assessment require the owner's credentials, account entitlements and infrastructure. The provider booking flags therefore remain `false` by default.

## Local verification record (current packaging pass)

- Python `compileall`: passed.
- `tests/test_milestone_62_64.py`: 12 passed, 1 skipped (optional LangChain integration dependency unavailable).
- `tests/test_admin.py`: 9 passed.
- Legacy `tests/test_smoke.py`: this packaging pass did not complete the entire file within the execution window. The first 17 tests reported passed before the runner stalled; the next test, when run independently, passed. Do not interpret this as a full-suite pass.
- SQLite Alembic upgrade to head, downgrade one revision, and re-upgrade to head: passed through revision 0011.
- PostgreSQL concurrency suite: not run against PostgreSQL; requires `TEST_POSTGRES_URL` and a disposable PostgreSQL service.
- Python 3.13 was used in this inspection environment. The documented target for local setup is Python 3.11.
- React production build: not run because the npm registry was unreachable and the environment had no cached frontend dependencies. JSX production compilation is therefore not claimed.
- Live Gemini, Duffel and Razorpay calls, real provider booking/cancellation, funded provider balance, production webhooks, and full backup-volume restore were not available here.

The archive is a feature-complete implementation candidate with provider and payment switches disabled by default, not a production-certified booking service. Complete the staging checklist and security gates before enabling live payments or bookings.
