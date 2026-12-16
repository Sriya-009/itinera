# Itinera Milestone 6.2–6.4: provider setup

## Primary provider selection

- **Flights:** Duffel Flights API. It supports offer requests, current offer retrieval, order creation, order retrieval and cancellation quotes/confirmation.
- **Hotels/stays:** Duffel Stays API. It supports location search, fetching room rates, quote creation, booking creation, retrieval and cancellation.
- **Customer payment:** Razorpay Checkout. The customer explicitly approves checkout. The server verifies the checkout signature and fetches the payment from Razorpay before it submits a provider booking.

SerpApi and FX-Port remain available for discovery/search-only use. They are not used as ticket or room reservation confirmations. Amadeus adapters remain only for legacy records/compatibility. New customer flight checkout is deliberately Duffel-only; the application does not route SerpApi or Amadeus search-only offers into a ticket checkout.

## Duffel setup

1. Create an organisation in the Duffel dashboard.
2. Create a test access token and configure `DUFFEL_ACCESS_TOKEN`.
3. Request/enable Duffel Stays product access separately if not already enabled.
4. Verify both flight and stays flows with Duffel test data.
5. Fund/enable the Duffel organisation balance according to the commercial agreement. The current implementation charges the Duffel organisation balance when it creates a flight order or stay booking. It does not pass the customer's Razorpay card to Duffel.
6. Only after sandbox and finance reconciliation are approved, set `DUFFEL_FLIGHTS_ENABLED=true` and/or `DUFFEL_STAYS_ENABLED=true`.

## Razorpay setup

Configure: `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET`. Register the public endpoint `/webhooks/razorpay` in the Razorpay dashboard for payment captured/failed events and use the webhook secret from that exact webhook configuration. Set `RAZORPAY_CHECKOUT_ENABLED=true` only after verifying test checkout, signature verification, webhook idempotency and provider failure/refund compensation.

The customer-facing React checkout loads Razorpay Checkout.js. A payment success callback is not itself treated as proof: Itinera checks the signature and retrieves the payment status/amount/currency from Razorpay; the webhook is also signature-verified and idempotently processed.

## Required environment

```env
DUFFEL_ACCESS_TOKEN=
DUFFEL_BASE_URL=https://api.duffel.com
DUFFEL_FLIGHTS_ENABLED=false
DUFFEL_STAYS_ENABLED=false
RAZORPAY_KEY_ID=
RAZORPAY_KEY_SECRET=
RAZORPAY_WEBHOOK_SECRET=
RAZORPAY_CHECKOUT_ENABLED=false
DATA_ENCRYPTION_KEY=
```

Use a generated Fernet key for `DATA_ENCRYPTION_KEY`; never commit secrets. Do not set booking flags to true until your account has the correct API product access and the full test workflow passes.

## Important financial and operational boundary

Razorpay captures the customer's payment first. Itinera then creates the Duffel order/booking using the organisation's Duffel balance. This requires sufficient Duffel balance and creates a reconciliation exposure between customer funds and provider funds. If Duffel returns an ambiguous timeout/5xx after the booking request, Itinera does not retry automatically; it marks the payment/booking for operator reconciliation to prevent duplicate bookings. Cancellation refunds returned to Duffel balance are not automatically the same as a refund to the customer's Razorpay payment. Operators must verify provider refund/cancellation terms and then initiate/track the Razorpay customer refund.

## Sandbox validation checklist

- [ ] Duffel test-mode flight search returns real provider offers.
- [ ] Selected offer retrieval/revalidation returns current price.
- [ ] Razorpay test order is created only after user approval.
- [ ] Captured payment is independently verified.
- [ ] Duffel flight order creation returns an order ID and booking reference.
- [ ] Duffel Stays search returns a search result.
- [ ] Fetch-all-rates returns a room rate ID.
- [ ] Quote creation returns a current quote and total.
- [ ] Razorpay test payment is captured and verified.
- [ ] Duffel stay booking returns a provider booking ID/status.
- [ ] Flight/stay cancellation is accepted by the provider.
- [ ] Razorpay refund is independently confirmed.
- [ ] Webhook duplicate/retry and PostgreSQL concurrency tests pass.
- [ ] Duffel and Razorpay reconciliation reports balance.
