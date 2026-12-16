# Provider setup — SerpApi flights + FX-Port hotels

This release is search-only. It does not create flight tickets or hotel reservations. Never interpret a saved booking draft as a confirmed reservation.

## 1. SerpApi Google Flights

1. Create a SerpApi account at https://serpapi.com/users/sign_up.
2. Open the API key page in your dashboard: https://serpapi.com/manage-api-key.
3. Copy your API key. Check the account plan and remaining search credits before testing; SerpApi usage may be subject to plan limits or charges.
4. Put the key in the backend project's `.env` file:

```env
SERPAPI_API_KEY=PASTE_YOUR_SERPAPI_KEY
```

The integration calls `engine=google_flights`, sets `gl=in` and `currency=INR`, and accepts three-letter IATA airport codes such as DEL and GOI. The result page includes a Google Flights link. The user must recheck price, baggage, fare rules and availability with the airline or seller. Itinera does not issue a ticket.

Official docs: https://serpapi.com/google-flights-api

## 2. FX-Port hotel search

1. Register at https://fx-port.com/register.
2. Open the API section of the dashboard and create a **sandbox** key with Read permission. A sandbox key starts with `fxp_test_`.
3. Add it to `.env`:

```env
FX_PORT_API_KEY=fxp_test_PASTE_YOUR_KEY
FX_PORT_HOTEL_RESIDENCY=in
FX_PORT_HOTEL_RADIUS_METERS=5000
```

The backend searches the typed city using FX-Port's locations endpoint, then runs a geo hotel search. Hotel prices are returned in the currency assigned to the FX-Port agency key. The search result price is the cheapest rate for the entire stay; it does not include room-level details or cancellation terms. Do not present it as a final quote.

FX-Port sandbox search can show hotel inventory, but sandbox booking is restricted to specific supplier test hotels. This application does not call pre-book, book, voucher or cancel endpoints.

Official docs: https://fx-port.com/docs/hotels
Sandbox limitations: https://fx-port.com/docs/hotels/sandbox-testing

## 3. Keep booking and payment disabled

Do not add Amadeus, Duffel or Hotelbeds credentials. Keep these settings in `.env`:

```env
FLIGHT_TICKETING_ENABLED=false
HOTEL_BOOKING_ENABLED=false
RAZORPAY_CHECKOUT_ENABLED=false
```

Razorpay credentials are not required. The app can save provider search results as local booking drafts; those drafts are not reservations, tickets or payments.

## 4. Restart and verify

After editing `.env`, stop and restart the FastAPI backend. Sign in and open **Flights** and **Hotels**. The capability endpoint is available at `http://127.0.0.1:8000/health/capabilities`. It reports whether each API key is configured; it does not prove the provider is currently reachable.
