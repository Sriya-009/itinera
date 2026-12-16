# Milestone 6.4 — Production security assessment

## Controls present in the source

- Customer authentication supports HttpOnly session cookies and a double-submit CSRF token for cookie-authenticated mutations. Legacy bearer-token clients remain supported. React does not persist customer JWTs in localStorage and requests cookie-mode login responses that omit the JWT body.
- Customer and admin authentication are separate. Admin token state is held in React memory and the existing admin API verifies a separate signing secret/session.
- Passenger and guest PII is encrypted at rest with the configured Fernet key.
- Provider checkout is fail-closed by default. Duffel flight/stays flags and Razorpay checkout remain disabled until explicitly enabled.
- Razorpay checkout signatures, server-side payment retrieval, webhook signatures, webhook event idempotency, durable processing leases and compare-and-set payment fulfillment are implemented in the existing backend.
- Ambiguous provider responses are placed into reconciliation instead of blindly retrying a booking.
- Flight cancellation is a two-step quote and explicit customer confirmation workflow; migration 0010 stores the pending provider cancellation quote ID.
- Docker build context excludes `.env`, keys, local databases, private user documents, FAISS data, caches and build artifacts. Python containers run as a non-root application user. Uploaded documents and FAISS indexes use persistent Docker volumes.
- Nginx applies TLS 1.2/1.3, HSTS, nosniff, frame, referrer, CSP and Permissions-Policy headers.
- Production config requires explicit CORS origins, trusted hosts, Redis rate limiting, strong JWT/admin secrets, Argon2 admin password hash and data encryption key.

## Important remaining risks / release gates

1. **Provider account access:** Duffel Stays product entitlement and live provider account permissions must be approved by Duffel. A configured API token alone does not prove a successful booking.
2. **Provider balance exposure:** The current workflow charges the customer through Razorpay, then charges the Duffel organisation balance. Keep sufficient provider balance and reconcile both ledgers. Customer payment refunds and provider refunds are separate operations.
3. **Currency:** Duffel offers use the organisation billing currency. Configure that currency as INR if the customer checkout is to remain INR. The app rejects non-INR booking totals rather than silently converting.
4. **Razorpay webhooks:** Register the correct production webhook URL and secret, validate duplicate delivery and delayed delivery, and reconcile provider booking status before refunds.
5. **PostgreSQL concurrency:** SQLite tests do not emulate PostgreSQL row locks. Run the opt-in concurrency suite against a disposable PostgreSQL instance before production.
6. **Backup restore:** Validate PostgreSQL, document-volume and FAISS-volume restore together. A database backup alone is insufficient.
7. **Frontend build:** Run `npm install` and `npm run build` in a network-enabled environment. This inspection environment could not reach the npm registry, so no successful production Vite build is claimed.
8. **Gemini/RAG live validation:** Install all dependencies, configure Gemini credentials, upload real travel documents and validate citations/retrieval quality. No live Gemini call was made in this environment.
9. **Browser/mobile testing:** Test customer/admin sessions, itinerary editor, Razorpay modal, booking/cancellation confirmation and document uploads on real mobile browsers. Static JSX parsing is not a substitute for browser E2E testing.
10. **External security assessment:** No penetration test, dependency vulnerability audit, infrastructure review or legal/payment compliance certification has been performed.

## Go/no-go

**Not approved for public production deployment yet.** The source now contains the core workflows and defensive controls, but production approval depends on provider credentials/entitlements, funded Duffel balance, Razorpay sandbox/live verification, full frontend build, PostgreSQL concurrency results, backup restore rehearsal and an external security review.
