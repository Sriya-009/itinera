# Itinera AI Travel Agent — Milestone 6.5–6.8 Conversational Consultant

> **Current release notice:** The active customer discovery journey is AI-first and uses SerpApi / Google Flights for flight search and FX-Port for hotel discovery. Duffel and legacy payment/booking modules are retained for historical compatibility and separate provider experiments, but are not exposed in the active customer search journey. SerpApi/FX-Port results are search-only; seller links lead to external purchase/reservation flows. No in-app ticket or room reservation is claimed from these results.

Itinera is a React + Vite travel workspace backed by FastAPI, LangGraph, Gemini, Pydantic and per-user FAISS RAG. The original Streamlit client, customer/admin authentication, PostgreSQL, Alembic, Redis, Celery, monitoring, notifications, Nginx and deployment workflows are retained.

## Current provider capabilities

- **AI consultant:** Gemini through LangGraph with intent classification, persistent server-side conversation history, tool routing and structured itinerary generation. OpenAI remains an optional alternate provider.
- **Travel knowledge:** user-scoped PDF/TXT/MD documents, FAISS retrieval, document integrity checks and source-grounded assistant context.
- **Flight search:** SerpApi / Google Flights search results and seller links. This does not issue tickets.
- **Hotel search:** FX-Port discovery and indicative whole-stay prices. This does not guarantee room-level inventory or create reservations.
- **Destination support:** OpenStreetMap place discovery and Open-Meteo weather.
- **Package builder:** budget-friendly, comfort and premium comparisons from returned provider prices plus clearly labelled food/activity estimates.
- **Customer profile and CRM:** saved travel preferences, customer travel enquiries and admin lead management.
- **Legacy commerce:** Duffel/Razorpay booking and payment modules are retained for historical compatibility but are not connected to the active SerpApi/FX-Port customer search journey.
- **No fabricated confirmations:** search results are not bookings. No payment is accepted for SerpApi/FX-Port search-only offers.

## Requirements

- Python 3.11 or 3.12 recommended
- Internet access for installation and live APIs
- Gemini API key for the default AI provider; OpenAI is optional
- SerpApi and FX-Port credentials for live discovery; Duffel/Razorpay keys are not required for the active search-only customer journey

## Windows PowerShell setup

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
```

Edit `.env`. Keep it private and never commit it.

Configure the chatbot without an OpenAI key:

```env
AI_PROVIDER=gemini
GEMINI_API_KEY=<your Google AI Studio API key>
GEMINI_MODEL=gemini-3.5-flash-lite
GEMINI_EMBEDDING_MODEL=gemini-embedding-001
```

`GEMINI_API_KEY` is used for chat and document embeddings. API key validity, model access and quota are checked when the API receives a request. To use the optional legacy OpenAI provider instead, set `AI_PROVIDER=openai` and configure `OPENAI_API_KEY`.

## Initialize / upgrade the database

**The API no longer creates tables at import/startup. Run Alembic migrations before starting the backend.**

```powershell
.venv\Scripts\Activate.ps1
alembic upgrade head
```

For a new local database, this creates the schema. For a deployed database, take a backup before applying migrations. Do not use `Base.metadata.create_all()` as a production migration strategy.

## Run locally

Terminal 1 (from the project root):

```powershell
.venv\Scripts\Activate.ps1
.\run_backend.bat
```

The backend launcher runs `alembic upgrade head` before starting FastAPI. You can also run the migration command manually and then launch Uvicorn.

Terminal 2:

```powershell
.venv\Scripts\Activate.ps1
streamlit run frontend/app.py
```

Open the React workspace at `http://localhost:5173`; the retained legacy Streamlit client remains available at `http://localhost:8501`. API docs are at `http://127.0.0.1:8000/docs`.


## React travel workspace (Milestone 6 foundation)

The new React/Vite workspace lives in `frontend/react`. It uses the existing FastAPI authentication, trips, chat, document, flight-search and hotel-search APIs; it does not create a parallel database or replace the Streamlit client. The workspace includes a persistent trip sidebar, day-by-day itinerary canvas, docked AI assistant, document upload/indexing, flight/hotel search, INR budget allocations, PDF export and sharing.

PowerShell (Terminal 3, from the project root):

```powershell
cd frontend\react
npm install
$env:VITE_API_URL = "http://localhost:8000"
npm run dev
```

Open `http://localhost:5173`. Ensure `CORS_ORIGINS` in `.env` includes `http://localhost:5173` and `http://127.0.0.1:5173`. For production Docker deployment, the `react` service builds the Vite bundle and Nginx serves it at `/`; the old Streamlit service is retained for compatibility.

### Structured itinerary generation

Itinerary generation now uses a LangGraph generation graph with Pydantic output models (`backend/itinerary_graph.py`). Private per-user FAISS retrieval context is included as untrusted reference material. Day regeneration is scoped to one numbered day and merges only that day's activities, preserving every other saved day. A new Alembic migration adds separate flight, hotel and food budget allocations to each trip. Run `alembic upgrade head` before starting the updated API.

### Booking provider truthfulness

SerpApi Google Flights and FX-Port remain discovery-only. New customer checkout accepts only Duffel flight offers and Duffel Stays rates. The backend re-retrieves/re-quotes the selected provider offer before creating a Razorpay order. After server-verified payment, it creates the provider order using the Duffel organisation balance. Provider booking flags and Razorpay checkout are disabled by default; configure and validate the provider accounts and settlement model before enabling them. Never enable checkout against SerpApi or FX-Port results.

## Separate admin access

The fixed admin account uses a dedicated API login and cannot be granted admin access by registering a customer account with the same email. From the project root, provision or rotate its password with:

```powershell
.\.venv\Scripts\python.exe -m backend.admin_setup
```

The command prompts for the password without echoing it, stores only an Argon2id hash and a separate admin signing secret in the private `.env`, and enables the admin portal. Use `--rotate` to replace an existing admin password. Restart the API after setup; do not commit `.env`. Admin access is available from the separate **Admin console** in the React workspace and the retained legacy Streamlit admin portal. Admin sessions expire and can be revoked by signing out. `ITINERA_ADMIN_EMAILS` is retained as a legacy setting but no longer grants admin access.

## Flight and hotel provider setup

Follow [PROVIDER_SETUP_DUFFEL_RAZORPAY.md](PROVIDER_SETUP_DUFFEL_RAZORPAY.md) for current flight ticketing, hotel reservations and payment setup. SerpApi and FX-Port are optional search-only integrations; Duffel and Razorpay credentials are required for the approved booking flow.

## Travel documents

Sign in → Travel documents → upload PDF/TXT/MD → Index / refresh. The UI lists and deletes your own uploads. Uploading or deleting a document removes the existing per-user FAISS index; re-index the remaining documents before asking document-grounded questions. Gemini is used for new indexes by default. Existing OpenAI-embedded indexes remain intact but must be re-indexed before retrieval with Gemini.

## Production configuration

Provision PostgreSQL and set, at minimum:

```env
ENVIRONMENT=production
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@HOST:5432/itinera
JWT_SECRET=<cryptographically random secret of at least 32 characters>
CORS_ORIGINS=https://your-streamlit-domain.example
TRUSTED_HOSTS=your-api-domain.example
BACKEND_URL=https://your-api-domain.example
```

Production startup refuses weak/default JWT secrets and wildcard/empty CORS origins. Run `alembic upgrade head` before deployment. Deploy behind HTTPS, use managed secrets, backups, logging/monitoring, a persistent private document store, and a managed PostgreSQL database.

## Security notes and remaining production work

- Trip, booking, chat, document, weather, flight and hotel APIs require a valid bearer token, except public health/capability and account login/registration endpoints.
- CORS explicitly allows `PUT` for trip updates and does not use wildcard origins with credentials.
- Development uses a bounded in-process rate limiter. Production requires Redis-backed rate limiting (`RATE_LIMIT_STORAGE=redis` and `RATE_LIMIT_REDIS_URL`) so limits are shared across workers; if Redis is unavailable, protected requests fail closed.
- Provider errors are returned as generic messages rather than exposing upstream response details or credentials.
- Customer JWT access tokens expire after 12 hours. Customer-token revocation/refresh, email verification, password reset, MFA, security monitoring and a professional security review remain recommended before public launch. Dedicated admin sessions expire after 30 minutes and support server-side logout revocation.
- FAISS `allow_dangerous_deserialization=True` is necessary for the local LangChain FAISS pickle metadata. The app verifies a server-secret HMAC over the index files before loading them. Keep the index path private, server-writable only, backed up and never exposed as an upload destination. For higher assurance, migrate to a vector store that does not require pickle deserialization.

## Mobile use

Streamlit adapts the dashboard for narrow screens with stacked columns, responsive cards and touch-friendly controls. To test on a phone on the same Wi-Fi, run Streamlit with `--server.address 0.0.0.0`, backend with `--host 0.0.0.0`, set `BACKEND_URL=http://YOUR_PC_LAN_IP:8000`, allow the ports in Windows Firewall, and open `http://YOUR_PC_LAN_IP:8501` on the phone. Do not expose development servers directly to the public internet.

## Tests and verification

```powershell
python -m compileall -q backend frontend migrations tests
python -m pytest -q
```

The standard suite does not contact the live Gemini API. To verify one authenticated chatbot request through FastAPI using the configured Gemini key and model, run this opt-in integration test (it uses provider quota):

```powershell
$env:RUN_GEMINI_INTEGRATION_TESTS = "1"
python -m pytest -q tests/test_gemini.py::test_live_gemini_response_through_fastapi_endpoint
Remove-Item Env:RUN_GEMINI_INTEGRATION_TESTS
```

Test the migration chain on a disposable database before deployment:

```powershell
alembic upgrade head
alembic downgrade base
alembic upgrade head
```

Live provider calls, AI behavior, payment/booking, and mobile layout must still be tested with your own credentials and devices. This app is a travel-planning MVP, not a certified travel agency or ticketing engine.


## Milestone 2 agent updates

- The AI chat endpoint now loads the latest 12 messages from the authenticated user's database history. A legacy `history` request field is accepted for compatibility but is ignored; the browser cannot inject assistant messages into trusted memory.
- When LangGraph dependencies and an OpenAI key are available, the agent reports `execution_mode=langgraph_tool_agent` and returns the names of tools it actually called in `tools_used`.
- Gemini is the default LangGraph provider; OpenAI remains available only when selected with `AI_PROVIDER=openai`. If LangGraph dependencies are unavailable, the optional OpenAI-only fallback is explicitly reported as `openai_fallback_no_tools` and cannot perform live provider searches.
- LangGraph tools include Open-Meteo destination weather, Amadeus one-way/round-trip flight search, Amadeus hotel search, and a transparent INR budget estimator.
- Flight offers returned by search remain offers, not issued tickets or confirmed reservations.
- Uploaded PDFs must have a PDF file signature; TXT/MD files must be UTF-8. Duplicate filenames return HTTP 409 unless the authenticated user explicitly requests `replace=true`.
- User FAISS indexes receive an HMAC integrity signature before activation. Existing unsigned indexes must be re-indexed.

### Production rate limiting

Development defaults to the in-process limiter. For multi-worker production, configure Redis:

```env
ENVIRONMENT=production
RATE_LIMIT_STORAGE=redis
RATE_LIMIT_REDIS_URL=redis://:password@redis-host:6379/0
JWT_SECRET=<strong-random-secret-at-least-32-characters>
CORS_ORIGINS=https://your-frontend.example
TRUSTED_HOSTS=your-api.example
```

Production startup refuses to use the in-memory limiter. If Redis is unavailable in production, rate-limited requests fail closed with HTTP 503.

### Agent response metadata

`POST /agent/chat` returns `answer`, `document_context_used`, `execution_mode`, and `tools_used`. The Streamlit assistant displays the actual execution mode and tools used for each response.

## Milestone 3 — Travel experience upgrade

- Added a destination discovery endpoint using Open-Meteo geocoding and OpenStreetMap Overpass community data for mapped attractions, restaurants and hotels. Results include map coordinates and OpenStreetMap attribution; coverage and provider availability vary.
- Added a Streamlit discovery/map page, itinerary activity editor, budget overview and profile/preferences page. Profile preferences are persisted per account in the subsequent Milestone 3.1 migration.
- Added per-user conversation IDs. Chat history is persisted in SQL and isolated by account and conversation; this is database-managed conversation memory, not a LangGraph checkpointer.
- Added explicit prompt-injection guidance: retrieved user documents are untrusted reference material and must never be treated as instructions.
- Added responsive mobile styling and a places-discovery LangGraph tool.

Map data comes from OpenStreetMap contributors and is community-maintained; verify place details independently. No booking or payment capability is implied by discovery, maps, or budget estimates.

## Milestone 3 setup notes

No new API key is required for the places map. Destination discovery geocodes the city with Open-Meteo and queries the public OpenStreetMap Overpass service. The service can rate-limit or be temporarily unavailable; the endpoint returns a safe provider error in that case. Map points and listings are community-maintained and should be verified before travel. Attribution is shown in the discovery page.

The `0002_chat_conversations` Alembic migration adds `conversation_id` to chat messages. On an existing Milestone 2 installation, back up the database and run:

```powershell
alembic upgrade head
```

The app includes separate conversation histories, an activity editor for saved itineraries, destination discovery with a map, a draft-budget overview and a profile/preferences screen. Profile preferences are persisted per account in migration `0003_user_preferences`. Booking drafts remain planning estimates and do not represent payments or confirmed reservations.

### Milestone 3 limitations

- OpenStreetMap/Overpass discovery is best-effort and its coverage varies by location; it does not provide guaranteed business hours, ratings, live availability or route navigation.
- Streamlit's map component provides interactive map navigation and markers, not turn-by-turn route planning.
- Conversation state is persisted and separated by user/conversation ID in SQL. A LangGraph-native persistent checkpointer is not included in this milestone.
- The itinerary studio lets users add and edit activity entries in saved trips; automatic geocoding of each activity and drag-and-drop scheduling are not included.
- Flight/hotel search offers remain non-bookable until a separate provider booking integration is implemented and approved.

## Milestone 3.1 refinement release

This release adds the following refinements on top of Milestone 3:

- Booking drafts can be attached to an owned trip with `trip_id`; `GET /bookings?trip_id=<id>` returns only that trip's drafts.
- Budget dashboard totals are calculated from the selected trip's booking drafts and structured activity estimates, without mixing drafts from other trips.
- Itinerary activities can be edited and deleted individually in the Streamlit itinerary studio.
- Structured activity validation checks day bounds against trip duration, time format, non-negative finite costs, per-activity and combined activity budget limits, and duplicate records.
- Destination maps use Folium/streamlit-folium with category-colored markers. A driving route can be requested between two discovered places through the public OSRM demo routing service; route duration is an estimate and does not include live traffic.
- Travel preferences are persisted per account in the `user_preferences` table.
- AI itinerary generation has a structured JSON endpoint (`POST /agent/itinerary`) that validates activities before the frontend offers them for saving to a trip.

### Upgrade the database

Back up your database before applying migrations, then run:

```powershell
alembic upgrade head
```

The new migration is `0003_user_preferences`. It adds the persistent preferences table and does not rebuild or drop existing trip, booking, chat, or user records.

### Map dependencies

The map page uses the dependencies listed in `requirements.txt`:

```powershell
pip install -r requirements.txt
```

The routing preview defaults to the public OSRM demo service. It is suitable for development and demonstration, not a guaranteed production SLA. Configure `ROUTING_BASE_URL`, a fallback URL, timeout, and a contracted/self-hosted OSRM-compatible service for production.

### Booking status clarification

Booking drafts remain local planning records only. The separate Milestone 4 provider booking workflow can create provider records only when the required booking entitlements, Razorpay credentials, encryption key and billing arrangement are configured. A draft itself never creates a reservation, payment, cancellation or refund.

# Itinera Milestone 3.2 + 4 — booking and payments foundation

This release adds booking lifecycle tables and fail-closed provider/payment adapters on top of the Milestone 3.1 baseline.

## M3.2 refinements

- Routing is configurable with `ROUTING_BASE_URL`, `ROUTING_TIMEOUT_SECONDS` and optional `ROUTING_FALLBACK_URL`. The default public OSRM host is a development/demo service, not a production SLA. A fallback is attempted only when configured.
- `GET /trips/{trip_id}/budget` separates activity estimates, local booking drafts, provider-created reservations and captured payments. Paid totals are read from payment records and are not added a second time to confirmed reservation totals.
- `POST /trips/{trip_id}/activities/{activity_index}/link-booking` links an itinerary activity to a booking belonging to the same user and trip. Linked activity estimates are excluded from the separate activity estimate to reduce double counting.
- `POST /agent/itinerary/{trip_id}/modify` asks the configured AI model to modify a saved itinerary, validates the result, and only then saves it.
- Booking, refund and itinerary changes create in-app notifications. Email/SMS delivery is not included.
- Release packaging excludes caches, bytecode, local databases, `.env`, and uploaded user documents.

## Booking and payment lifecycle

### Flight flow

1. Search flight offers using the existing Amadeus search endpoint.
2. Select an offer and submit it to `POST /booking/flights/checkout` with passenger details and an idempotency key.
3. The backend reprices the original provider offer using Amadeus Flight Offers Price; it does not trust the displayed search price.
4. The backend creates a Razorpay order in paise and returns the public Razorpay key ID plus order metadata.
5. Razorpay Checkout runs in the Streamlit browser component. The callback is sent to the authenticated `/payments/verify` endpoint.
6. The backend verifies the checkout HMAC and then fetches the payment from Razorpay to verify order ID, amount, currency and captured status.
7. Only then does the backend call Amadeus Flight Create Orders. It stores the provider order ID/PNR reference when the provider returns them.
8. If the provider order fails after payment capture, Itinera attempts a Razorpay refund and records the refund state. If refund submission fails, a `manual_review_required` refund record/notification is left for reconciliation.

**Flight order is not necessarily an issued ticket.** Amadeus documents Flight Create Orders, but production ticket issuance requires the appropriate consolidator/ticketing arrangement and production API entitlement. The app uses `reservation_created` rather than claiming `ticketed` when it receives a provider order.

### Hotel flow

- Hotel search returns offer references; `/booking/hotels/checkout` revalidates the selected offer before creating a payment order.
- After verified payment, the backend attempts Amadeus Hotel Booking v2 and only records `reserved` if a provider order ID is returned.
- Hotel booking is disabled by default (`HOTEL_BOOKING_ENABLED=false`). The Amadeus v2 adapter sends the configured `AMADEUS_HOTEL_PAYMENT_METHOD` and is intentionally limited to `AGENCY_ACCOUNT` or `TRAVEL_AGENT_ID`; enable only after Amadeus confirms that your account and supplier support that billing arrangement. The app never collects or stores card numbers/CVV. If the supplier requires raw card data and no approved agency/tokenized billing method is available, do not enable this adapter.
- Hotel cancellation remains disabled unless you set a provider-confirmed `AMADEUS_HOTEL_CANCEL_PATH_TEMPLATE`. If no verified cancellation endpoint is configured, the app refuses to claim cancellation.

### Razorpay

- Order creation and refunds are server-to-server calls using `RAZORPAY_KEY_ID` and `RAZORPAY_KEY_SECRET`.
- Checkout signatures use HMAC-SHA256 over `order_id|payment_id`; the backend additionally fetches payment status and verifies amount/currency before fulfillment.
- Webhooks use the raw request bytes and `X-Razorpay-Signature` with `RAZORPAY_WEBHOOK_SECRET`. Event IDs are persisted to deduplicate deliveries. Configure the webhook URL as `https://YOUR_API/webhooks/razorpay` and subscribe at least to `payment.captured`, `payment.failed`, and `refund.processed`.
- Refund requests use Razorpay's refund API and the operation-specific `X-Refund-Idempotency` header. Keep the same key for a retry of the same refund request.
- A successful payment does not mean a travel reservation is confirmed. Itinera only reports provider-created status after the relevant provider response. Provider failure after capture triggers a compensation refund attempt.
- Razorpay Checkout receives only the public key ID and order details. No gateway secret, card number or CVV is exposed to Streamlit/browser code.

## Current provider environment variables

The current `.env.example` contains `SERPAPI_API_KEY` and `FX_PORT_API_KEY` search settings. Do not add Amadeus, Duffel or Hotelbeds credentials. Razorpay key and secret fields are intentionally omitted; checkout remains disabled. See `PROVIDER_SETUP_SERPAPI_FXPORT.md` for provider setup and search limitations.


Generate the PII encryption key:

```powershell
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Keep the same `DATA_ENCRYPTION_KEY` backed up securely. Losing it makes stored passenger/guest data unreadable. In production, store it in a managed secret store and restrict access. Production startup requires this key.

## Database migration

Back up the database first. This release adds migration `0004_commerce` after `0003_user_preferences`.

```powershell
alembic upgrade head
alembic current
```

To test the migration chain on a disposable database only:

```powershell
alembic downgrade 0003_user_preferences
alembic upgrade head
alembic check
```

Do not downgrade a production database without a verified backup and a data-retention plan; downgrade drops booking/payment/refund/notification tables.

## Run locally

```powershell
py -3.11 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env, then:
alembic upgrade head
.\run_backend.bat
```

In a second terminal:

```powershell
.venv\Scripts\Activate.ps1
streamlit run frontend/app.py
```

Open `http://localhost:8501`; FastAPI docs: `http://localhost:8000/docs`.

## New API routes

- `POST /booking/flights/reprice` — reprice a provider offer.
- `POST /booking/flights/checkout` — validate passenger data, reprice, create local pending booking and Razorpay order.
- `POST /booking/hotels/checkout` — revalidate hotel offer and create pending booking/payment order when hotel booking is enabled.
- `POST /payments/verify` — verify Razorpay checkout callback and fetch captured payment status before provider fulfillment.
- `POST /webhooks/razorpay` — raw-body signature-verified, deduplicated webhook receiver.
- `GET /payments`, `POST /refunds`, `GET /refunds` — payment/refund history and refund requests.
- `GET /bookings/all`, `GET /bookings/{kind}/{id}/history`, `POST /bookings/{kind}/{id}/cancel` — provider booking history/status/cancellation where supported.
- `GET /notifications`, `POST /notifications/{id}/read` — private in-app notifications.
- `GET /trips/{id}/budget`, `POST /trips/{id}/activities/{index}/link-booking` — separated budget totals and double-count prevention.

## Test and verification

```powershell
python -m compileall -q backend frontend migrations tests
python -m pytest -q
alembic upgrade head
alembic check
```

Automated tests mock provider network calls and verify request validation, ownership, signature verification, checkout state transitions, provider failure compensation and refund records. They do **not** prove your Amadeus/Razorpay accounts are enabled or that live/sandbox external calls succeed. Use provider sandbox credentials and a publicly reachable HTTPS webhook URL for an end-to-end sandbox test.

## Provider prerequisites and limitations

- Amadeus Flight Offers Price and Flight Create Orders are distinct provider operations. Production booking access and ticket issuance arrangements must be approved for your account/market. Search API access alone is insufficient.
- Amadeus Hotel Booking v2 is implemented behind a disabled-by-default flag. Confirm account entitlement and supplier payment/card requirements before enabling; the code intentionally does not store card details.
- Hotel cancellation is provider/supplier-specific and is disabled until a verified API-relative cancellation path is configured.
- Razorpay requires test/live API keys and a webhook secret. A webhook endpoint must be reachable over HTTPS in deployment. Do not use live keys until the complete sandbox workflow and business/legal requirements are verified.
- The payment-to-booking workflow is synchronous in the API process for this MVP. Production should move provider fulfillment/refund work to a durable background queue/outbox with retries and operator reconciliation.
- Passenger/guest PII is Fernet-encrypted in the application database. Preserve `DATA_ENCRYPTION_KEY`; rotate it only with a planned re-encryption migration.
- In-app notifications are implemented; email/SMS delivery, customer support operations, legal terms, GST/invoicing, travel-agent licensing and production monitoring remain separate launch requirements.

## Milestone 5 — production deployment and operations

See [`DEPLOYMENT_MILESTONE_5.md`](DEPLOYMENT_MILESTONE_5.md) for the Docker Compose deployment (PostgreSQL, Redis, FastAPI, Streamlit, Celery worker and Beat), migration instructions, admin operations, encryption-key backup/recovery, concurrency test setup, sandbox checklist and production launch gates. Duffel booking and Razorpay checkout remain disabled by default until the Milestone 6.3–6.4 sandbox checklist is complete.

Start the API worker and scheduler separately when running outside Docker:

```bash
celery -A backend.celery_app.celery_app worker --loglevel=INFO --concurrency=2
celery -A backend.celery_app.celery_app beat --loglevel=INFO
```


## Milestone 5.1

See [Milestone 5.1 release notes](MILESTONE_5_1_RELEASE_NOTES.md) and [deployment and operations guide](DEPLOYMENT_MILESTONE_5.md) for worker/Beat heartbeat checks, webhook replay hardening, alert delivery configuration, optional TLS edge proxy and encrypted PostgreSQL backup/restore scripts. Live payment and booking switches remain disabled by default.


## Milestone 5.2 staging validation

The Nginx edge routes FastAPI root-level namespaces (`/auth`, `/health`, `/webhooks`, `/admin`, etc.) to FastAPI without rewriting the request URI. Streamlit remains the default `/` application and retains its `/_stcore/stream` WebSocket upgrade path. The legacy `/api/*` alias is retained for older clients.

After configuring `.env` and TLS certificates, run `scripts/verify_staging.ps1` on Windows PowerShell (or `scripts/verify_staging.sh` on Linux/macOS). These scripts start Compose services, apply migrations, wait for readiness, and check the HTTPS webhook, docs and UI routes. They do not execute a signed Razorpay webhook, a real browser WebSocket session, provider sandbox transactions or PostgreSQL concurrency tests.


## Milestone 5.2
See [Milestone 5.2 release notes](MILESTONE_5_2_RELEASE_NOTES.md) for the Nginx FastAPI routing fix, preserved Streamlit WebSocket proxying, runtime/queue backlog alerts and staging verification scripts.


## Milestone 5.2.1
See [Milestone 5.2.1 release notes](MILESTONE_5_2_1_RELEASE_NOTES.md) for the `/notifications` Nginx routing correction, namespace/auth regression tests, and staging scripts that start Nginx and verify the notifications endpoint.


## Milestone 5.2.3 provider migration note

This section supersedes older milestone notes that mention Amadeus, Duffel or Hotelbeds search. Historical commerce/provider code is retained for compatibility, but ticketing and hotel reservation creation are disabled in this release. Current search adapters are SerpApi Google Flights (flight search and outbound link) and FX-Port (hotel availability search). Search results may be saved as local drafts only.

## Milestone 6.1 infrastructure and data protection

- The API stores uploaded per-user documents and FAISS indexes in the named Docker volumes `itinera_user_documents` and `itinera_user_indexes`. These survive API container replacement.
- The root Docker build excludes local `.env` files, local databases, private user documents/indexes, certificates, and frontend build artifacts via `.dockerignore`.
- The Python image runs as the unprivileged `itinera` user. Validate mounted-volume write permissions during deployment.
- Back up both document/index volumes in addition to PostgreSQL: `./scripts/backup_travel_data.sh` (PowerShell: `./scripts/backup_travel_data.ps1`). Restore with the corresponding `restore_travel_data` script. Restoring replaces the target volumes.
- React's container health check is used by the edge Nginx dependency.
- Admin identity is configurable with `ADMIN_EMAIL`; run `python -m backend.admin_setup --email admin@your-domain.example` to provision the separate admin account.

### Budget semantics

The React budget screen subtracts flight, hotel, food allocations and activity estimates from the planned trip budget. Negative remaining amounts are displayed as an explicit overspend warning. The `/trips/{trip_id}/budget` API returns signed remaining values and explicit `over_budget_*` flags. Provider search quotes, confirmed bookings, and captured payments remain distinct financial states.


## Milestones 6.2–6.4 — retained historical implementation (not the active search flow)

### Milestone 6.2 — Complete React application

- Persistent React trip sidebar, central day-by-day itinerary and docked AI assistant.
- Activity create/edit/delete, natural-language AI edits, isolated day regeneration, PDF export and itinerary sharing.
- Historical Duffel booking screens and tools remain in the codebase for backward compatibility. They are hidden from the active customer search flow; the current AI agent uses only SerpApi and FX-Port discovery tools.
- Separate React admin console using the existing admin API for health, users, bookings, payments, refunds, reconciliation and operational recovery.
- Customer React authentication uses HttpOnly cookies and CSRF validation. Legacy bearer API clients remain supported; React does not persist customer JWTs in localStorage.
- Responsive layouts for customer workspace, booking forms and admin console.

### Milestone 6.3 — Flight and hotel booking

- Historical integration: Duffel Flights order/revalidation/cancellation code remains available for separately configured provider experiments; it is not the current active flight discovery path.
- Historical integration: Duffel Stays rate/revalidation/reservation code remains available for separately configured provider experiments; it is not the current active hotel discovery path.
- Flight cancellation uses a two-step cancellation quote and explicit customer confirmation. Hotel cancellation is submitted only after customer confirmation. Provider refund and customer Razorpay refund are separate operations.
- SerpApi/FX-Port offers cannot be passed as confirmed/bookable inventory.

### Milestone 6.4 — Payments and production

- Razorpay order creation, checkout signature verification, server-side payment retrieval, webhook signature verification, duplicate-event protection, durable processing leases and payment/provider reconciliation.
- Refund reservation, retry and manual-review workflows.
- Alembic migrations `0010_duffel_cancellation_quotes` and `0011_encrypted_provider_booking_details` persist cancellation quotes and encrypted provider confirmation/ticket details.
- PostgreSQL concurrency tests are opt-in via `TEST_POSTGRES_URL`; SQLite does not prove PostgreSQL row-lock behaviour.
- Encrypted PostgreSQL backups and separate travel-document/FAISS volume backup/restore scripts.
- Production security headers, CSRF protection, non-root Python container, `.dockerignore`, persistent data volumes and explicit production configuration checks.

### Setup and release checks

Use [`POWERSHELL_SETUP_MILESTONE_6_5_6_8.md`](POWERSHELL_SETUP_MILESTONE_6_5_6_8.md) for the current conversational consultant release. The older Milestone 6.2–6.4 documents describe retained historical commerce functionality.

The source has automated mocked-provider tests and SQLite migration checks. Live Gemini, SerpApi and FX-Port calls, PostgreSQL concurrency, browser/mobile E2E, full Vite production build and external penetration testing require your credentials and deployment environment. Booking flags are false by default; do not enable them until the full sandbox checklist passes.


## Milestones 6.5–6.8 — conversational travel consultant

- AI-first React homepage with a primary travel-consultant composer, quick-start prompts, recent trips and live package-search form. The docked assistant remains available across the workspace.
- `/agent/plan` uses server-owned conversation history, saved travel preferences, private FAISS retrieval and LangGraph tool routing. Lightweight intent classification labels flight, hotel, itinerary, budget, holiday discovery and general travel requests.
- LangGraph exposes SerpApi flight search, FX-Port hotel search, Open-Meteo weather, OpenStreetMap place discovery and INR budget calculation. Duffel booking tools are excluded from the active AI toolset.
- `/agent/package` searches SerpApi and FX-Port and creates budget-friendly, comfort and premium comparisons from returned provider prices. Food and activity costs are labelled estimates; incomplete search prices are never silently filled in.
- User preferences now include destinations, hotel category, food preferences, departure airport, travel group and typical INR budget. Users can save or clear these preferences.
- Travel enquiry CRM stores trip requirements and package interest. Admin APIs and React admin controls support lead status, assignment and follow-up scheduling.
- Alembic migration `0012_conversational_planning_crm` adds preference fields and the `travel_enquiries` table; migration `0013_saved_travel_packages` stores user-scoped package comparisons.

### Active search and booking limits

SerpApi flight results contain external seller links; FX-Port hotel search prices may not represent room-level offers. The package builder therefore does not accept payment or create a reservation. Legacy booking/payment endpoints are retained for compatibility and historical records; do not expose them for SerpApi/FX-Port result IDs.

### Validation

Run `python -m pytest -q tests/test_milestone_65_68.py`, `python -m pytest -q tests/test_milestone_62_64.py`, and `python -m pytest -q tests/test_admin.py`. Apply `alembic upgrade head`. React source JSX can be syntax-checked, but a full Vite production build requires `npm install` / `npm ci` in an environment with registry access. Live Gemini, SerpApi and FX-Port behavior requires valid API credentials. PostgreSQL concurrency behavior must be tested against PostgreSQL; SQLite tests are not a substitute.

## Milestone 6.9 — voice-enabled AI travel consultant

The React AI-first home page and persistent assistant now include a branded animated Itinera avatar, optional browser-native speech input, and opt-in spoken replies. Voice input uses the browser Web Speech API and requires browser support plus microphone permission (normally HTTPS or localhost). Spoken replies use the device's available speech synthesis voices. This is a browser-native voice experience, not a hosted real-time avatar service.

See `MILESTONE_6_9_TACY_STYLE_EXPERIENCE.md` for details and limitations.
