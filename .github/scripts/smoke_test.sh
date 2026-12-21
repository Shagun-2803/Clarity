#!/usr/bin/env bash
# End-to-end check of the Docker Compose stack, run by CI after `docker compose up`.
# Everything goes through nginx on http://localhost, like a browser would.
set -euo pipefail

BASE=http://localhost
PASSWORD="smoke-$(openssl rand -hex 8)"

json() { python3 -c "import json,sys; d=json.load(sys.stdin); print($1)"; }
# Fetch first, then search: `curl | grep -q` can fail under pipefail when grep exits early.
contains() { local page; page=$(curl -fsS "$1"); grep -qF "$2" <<<"$page"; }

echo "Waiting for the stack..."
for i in $(seq 1 60); do
  if curl -fsS "$BASE/api/schema/" -o /dev/null 2>/dev/null; then break; fi
  if [ "$i" = 60 ]; then echo "Backend did not come up in time"; exit 1; fi
  sleep 2
done

echo "1. nginx serves the React app"
contains "$BASE/" '<div id="root">'
contains "$BASE/subscriptions" '<div id="root">'   # SPA route falls back to index.html

echo "2. Django static files are collected and served by nginx"
curl -fsS "$BASE/static/admin/css/base.css" -o /dev/null

echo "3. API docs are reachable"
contains "$BASE/api/docs/" "/api/schema/"

echo "4. The API requires authentication"
code=$(curl -s -o /dev/null -w '%{http_code}' "$BASE/api/transactions/")
[ "$code" = 401 ] || { echo "expected 401, got $code"; exit 1; }

echo "5. Seed the demo user and log in (migrations ran on PostgreSQL)"
docker compose exec -T backend python manage.py seed_demo --password "$PASSWORD"
TOKEN=$(curl -fsS -X POST "$BASE/api/auth/login/" -H 'Content-Type: application/json' \
  -d "{\"username\": \"demo\", \"password\": \"$PASSWORD\"}" | json 'd["access"]')
AUTH="Authorization: Bearer $TOKEN"

echo "6. The features answer with data"
n=$(curl -fsS -H "$AUTH" "$BASE/api/transactions/" | json 'len(d)')
[ "$n" -gt 200 ] || { echo "expected seeded transactions, got $n"; exit 1; }
curl -fsS -H "$AUTH" "$BASE/api/dashboard/forecast/" | json 'd["total"]["forecast"]' > /dev/null
curl -fsS -H "$AUTH" "$BASE/api/dashboard/anomalies/" | json 'len(d["anomalies"])' > /dev/null
series=$(curl -fsS -H "$AUTH" "$BASE/api/transactions/recurring/" | json 'len(d["series"])')
[ "$series" -ge 9 ] || { echo "expected >= 9 recurring series, got $series"; exit 1; }
top=$(curl -fsS -X POST -H "$AUTH" -H 'Content-Type: application/json' \
  -d '{"description": "NETFLIX.COM"}' "$BASE/api/transactions/suggest-category/" \
  | json 'd["suggestions"][0]["category_name"]')
[ "$top" = "Subscriptions" ] || { echo "expected Subscriptions, got $top"; exit 1; }

echo "All smoke tests passed."
