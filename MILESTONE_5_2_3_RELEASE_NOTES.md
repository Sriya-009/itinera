# Milestone 5.2.3 — India-friendly travel search adapters

## Changes
- Removed Duffel flight and Hotelbeds hotel credential dependencies from the active provider path.
- Added SerpApi Google Flights search with INR/India locale and a Google Flights outbound link.
- Added FX-Port hotel location lookup and geo-search with configurable residency and radius.
- Updated FastAPI capabilities, LangGraph tool descriptions, Streamlit search pages and local draft provider labels.
- Kept flight ticketing, hotel reservation creation and Razorpay checkout disabled.
- No database schema changes or migrations.

## Honest limitations
- SerpApi returns search information and Google Flights links; it does not issue tickets. Seller prices and availability can change.
- FX-Port hotel search results show a cheapest whole-stay search price, not a room-specific final quote. This release does not call hotel booking endpoints.
- Provider calls require user-supplied API keys and provider account quotas/limits.
