# Milestone 6.9 — TACY-style conversational experience

## Added in this upgrade

- Branded animated Itinera virtual-consultant avatar treatment on the AI-first home screen and docked assistant.
- Browser-native voice input using the Web Speech API (`SpeechRecognition` / `webkitSpeechRecognition`). The user reviews the captured transcript before sending it to the AI.
- Optional spoken assistant replies using browser `speechSynthesis`; voice replies are opt-in and can be switched off.
- Voice controls are available on the home consultant composer and the persistent right-side assistant.
- Microphone permission and unsupported-browser states are shown explicitly.
- Responsive avatar and voice controls, including reduced-motion support.

## Existing TACY-inspired capabilities retained

- AI-first conversational travel consultant powered by the existing Gemini/LangGraph backend.
- Server-side conversation history and saved travel preferences.
- Live SerpApi flight discovery and FX-Port hotel discovery.
- Live-result-based package comparisons with budget-friendly, comfort and premium tiers.
- Itinerary creation and natural-language editing.
- Customer enquiries, saved packages and React admin lead management.
- Existing authentication, FAISS/RAG, admin, database, migrations, Redis/Celery and operations features.

## Voice limitations

Voice input depends on browser support for Web Speech API and microphone permission. It generally requires HTTPS or localhost. Spoken replies use the browser/device's installed speech voices; this is not a hosted neural voice/avatar service and does not send audio to a third-party voice provider. Voice recognition quality and available languages depend on the browser and device.

## Provider truthfulness

SerpApi flight discovery and FX-Port hotel discovery remain search-only in this customer flow. Seller links and provider-returned data are not represented as Itinera-issued tickets or confirmed hotel reservations. No fake offers, prices, bookings or payment confirmations are created.

## Validation

- React JSX transpilation/parser diagnostics: 0.
- Python compilation: passed.
- Targeted regression suites: 26 passed, 1 skipped.
- Vite production build: not run because frontend dependencies are not installed in this environment and npm registry/cache access was unavailable.
- Live Gemini, SerpApi and FX-Port calls: not run without user credentials.
