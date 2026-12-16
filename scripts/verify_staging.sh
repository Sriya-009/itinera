#!/usr/bin/env bash
set -euo pipefail
BASE_URL="${BASE_URL:-https://localhost}"
[[ -f .env ]] || { echo "Missing .env; copy .env.example and configure it first." >&2; exit 1; }
docker compose build
docker compose up -d postgres redis
docker compose run --rm api alembic upgrade head
docker compose up -d api streamlit worker beat
docker compose --profile edge up -d nginx
ready_file="$(mktemp)"
trap 'rm -f "$ready_file"' EXIT
healthy=0
for _ in $(seq 1 48); do
  if curl -kfsS "$BASE_URL/health/ready" >"$ready_file"; then healthy=1; break; fi
  sleep 5
done
[[ "$healthy" == 1 ]] || { docker compose ps; docker compose logs --tail 100 api worker beat; echo "Readiness timeout" >&2; exit 1; }
python - "$ready_file" <<'PY'
import json, sys
with open(sys.argv[1], encoding='utf-8') as f: data=json.load(f)
assert data.get('status') == 'ready', data
PY
status="$(curl -ksS -o /dev/null -w '%{http_code}' "$BASE_URL/webhooks/razorpay")"
[[ "$status" == "405" ]] || { echo "Expected FastAPI 405 for GET webhook, got $status" >&2; exit 1; }
status="$(curl -ksS -o /dev/null -w '%{http_code}' "$BASE_URL/notifications")"
[[ "$status" == "401" ]] || { echo "Expected FastAPI 401 for unauthenticated notifications, got $status" >&2; exit 1; }
curl -kfsS "$BASE_URL/docs" | grep -qi swagger-ui
curl -kfsS "$BASE_URL/" >/dev/null
echo "Staging HTTP route checks passed. Verify Streamlit WebSocket in a browser and inspect worker/beat/nginx logs."
