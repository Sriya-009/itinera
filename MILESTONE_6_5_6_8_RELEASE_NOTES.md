# Itinera AI Travel Agent — Milestones 6.5–6.8

## Implemented

- AI-first React home screen and persistent docked assistant.
- Server-side conversational planning endpoint with saved conversation history, saved user preferences, FAISS context and LangGraph tools.
- Intent classification for holiday discovery, flight search, hotel search, itinerary, budget and general travel assistance.
- Active LangGraph search tools are SerpApi, FX-Port, Open-Meteo and OpenStreetMap; Duffel booking tools are not exposed to the active AI customer journey.
- Live package builder calls SerpApi and FX-Port and compares budget-friendly, comfort and premium tiers. Food and activity totals are clearly marked as estimates. Search-only results never create a reservation or payment.
- Expanded user preferences and clear/delete operation.
- Travel enquiry CRM, customer enquiry history and admin lead status/assignment/follow-up controls.
- User-scoped saved package snapshots with list/delete endpoints for later comparison.
- Alembic migration `0012_conversational_planning_crm` and `0013_saved_travel_packages`.

## Provider truthfulness

SerpApi Google Flights provides search results and seller links, not ticket issuance. FX-Port hotel search does not by itself create a room-level reservation. The active customer flow directs users to seller links. Legacy Duffel/Razorpay modules and records are retained for compatibility, but not used as active search tools or as a way to convert SerpApi/FX-Port search results into bookings.

## Configuration

Existing `GEMINI_API_KEY`, `SERPAPI_API_KEY`, and `FX_PORT_API_KEY` remain the relevant keys. No new provider key is required for this milestone. If a key is absent, the corresponding feature must fail with a clear provider-configuration message; no mock data is substituted.

## Validation performed

- New Milestone 6.5–6.8 tests: 4 passed.
- Milestone 6.2–6.4 regression tests: 12 passed, 1 skipped.
- Admin regression tests: 9 passed.
- Python compilation: passed.
- React JSX transpile/parser diagnostics: 0.
- SQLite Alembic upgrade to 0012, downgrade to 0011, and re-upgrade to 0012: passed.
- Full historical test suite: timed out in this environment; no full-suite pass is claimed.
- Vite production build: not run because npm registry access timed out.
- Live Gemini, SerpApi and FX-Port requests: not run without user's provider credentials.
- PostgreSQL concurrency: not run without PostgreSQL service.
