# Milestone 6 — React workspace and structured itinerary foundation

## Implemented in this source upgrade
- Added a React 18 + Vite workspace with a persistent trip sidebar, central day-by-day itinerary, docked AI assistant, responsive layouts and authenticated calls to the existing FastAPI API.
- Retained the original Streamlit client and existing FastAPI, SQLAlchemy, Alembic, PostgreSQL, Redis, Celery, monitoring, Nginx, customer authentication and separate admin API. The Streamlit admin portal remains in the retained client.
- Added LangGraph itinerary generation with Pydantic response models and Gemini structured output; document retrieval context is user-scoped FAISS content.
- Added one-day regeneration that replaces only the requested day's activities and preserves all other days and non-day itinerary metadata. Reworked natural-language saved-itinerary edits to use the structured graph.
- Added category-level INR budget allocations for flights, hotels and food, with a new Alembic migration. Existing activity estimates and booking/payment amounts remain separately represented.
- Added document text preview for PDF/TXT/MD uploads, FAISS indexing controls, packing and travel-document checklists, PDF export and sharing.
- Added AI comparison actions for live flight/hotel search results. Search results remain explicitly distinguished from confirmed bookings.

## Explicit provider limitations — not represented as completed
- SerpApi Google Flights is a search/seller-link provider; it does not issue tickets or expose a ticket-order API for these results.
- The active FX-Port adapter in this source version is a hotel search adapter; it does not currently provide a verified room-level booking workflow in this application.
- Therefore the application does not create flight tickets or hotel reservations from these search results, and it does not enable payment or emit fake booking confirmations. A supported ticketing and hotel reservation provider, account credentials, sandbox access and provider-side validation are prerequisites for the requested end-to-end booking workflow.
- The source archive contains no actual travel reference corpus beyond the travel_documents README. The FAISS pipeline is retained and integrated, but users must upload their own reference documents before RAG can ground itinerary generation.

## Verification performed in the build environment
- Python compileall: passed.
- `tests/test_smoke.py`: 60 passed.
- `tests/test_admin.py`: 9 passed.
- `tests/test_postgres_concurrency.py`: 3 skipped (requires PostgreSQL test configuration).
- Alembic SQLite upgrade from base through `0009_trip_budget_allocations`: passed.
- React JSX syntax transpilation using the locally available TypeScript parser: passed.
- Full Gemini integration tests and Vite production bundle could not be executed in this environment: the Gemini LangChain/LangGraph packages are not installed in the runtime, and npm registry DNS resolution failed. Install the declared Python and npm dependencies on the target machine before running those checks.
