# Itinera Milestone 6.1 — Infrastructure & budget hardening

This incremental release is based on the supplied Milestone 6 Upgrade ZIP. It does not replace the application architecture or enable unsupported booking workflows.

## Implemented

- Added a root `.dockerignore` excluding `.env` files (while retaining `.env.example`), local DBs, private document/index directories, certificates, dependency folders, and build artifacts.
- Added persistent named Docker volumes for `/app/user_documents` and `/app/user_indexes` on the API service.
- Added PowerShell and shell scripts to back up and restore both named volumes. Restore requires explicit confirmation and replaces volume contents.
- Updated the Python image to run as the unprivileged `itinera` user and create the private storage directories.
- Added a React container health check and made edge Nginx wait for React health. The React nginx:alpine image supplies BusyBox `wget`.
- Removed the hard-coded administrator email restriction. Admin setup now supports a configurable `ADMIN_EMAIL`; `.env.example` uses `admin@example.com` as a placeholder. Admin authentication remains separate and requires the configured bootstrap flag, Argon2 password hash, and signing secret.
- Updated the budget screen to include flight, hotel and food allocations plus activity estimates, and show an explicit overspend warning instead of clamping negative remaining budget to zero.
- Updated the budget API to return signed remaining values and explicit over-budget flags. Provider quotes, drafts, confirmed reservations and captured payments remain distinct.
- Updated README deployment and backup guidance.

## Validation performed in this environment

- ZIP integrity: passed.
- Python compilation (`compileall`): passed.
- Docker Compose YAML parsing: passed; 8 services recognized.
- Existing `tests/test_smoke.py` suite: 61 passed before adding the new over-allocation regression.
- `tests/test_admin.py`: 9 passed.
- Targeted budget, day-regeneration, admin-setup and new over-allocation regression tests: 4 passed (in a focused run).
- A later combined/full-suite rerun timed out in this execution environment; it is not reported as a full-suite pass.
- Gemini tests: 5 failed, 5 passed, 1 skipped because `langchain_google_genai` is not installed in this execution environment; no live Gemini API call was performed.
- React production build: not verified. npm registry/network access timed out while attempting to generate the lockfile; no `package-lock.json` was produced and the Dockerfile therefore retains `npm install` rather than switching to a broken `npm ci`.
- Docker runtime, PostgreSQL concurrency tests, and live SerpApi/FX-Port integrations: not verified.

## Still not implemented / not production-ready

- Secure HttpOnly cookie/CSRF migration; the existing bearer-token/localStorage authentication remains.
- Full React admin dashboard; existing admin functionality remains available through the existing client/API.
- Real flight ticketing and hotel reservation provider APIs. SerpApi and the current FX-Port adapter remain search-only in this release.
- Provider-backed payment, booking confirmation, cancellation and refund workflows for these search providers. Booking remains fail-closed.
- Live Gemini validation and a populated, independently verified travel-document corpus. The FAISS upload/index/retrieval mechanism remains available, but the archive does not contain a curated knowledge corpus.

## Setup notes

See `POWERSHELL_SETUP_MILESTONE_6_1.md` for Windows setup and volume backup/restore commands.

1. Copy `.env.example` to `.env`; set a unique `POSTGRES_PASSWORD`, strong `JWT_SECRET`, and required provider keys.
2. Set `ADMIN_EMAIL` to the intended administrator address. Provision the separate admin credentials with `python -m backend.admin_setup --email admin@your-domain.example`.
3. Start with `docker compose up --build -d`.
4. Back up PostgreSQL and the two Itinera data volumes. Run `./scripts/backup_travel_data.sh` or `./scripts/backup_travel_data.ps1`.
5. Do not enable booking or payment for provider search results. No fake confirmations have been added.
