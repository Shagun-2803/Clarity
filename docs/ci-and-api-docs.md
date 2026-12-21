# Task 5: CI, API documentation, architecture diagram, how to run

## 1. Continuous integration (`.github/workflows/ci.yml`)

Runs on every push to `main` or a `feature/**` branch, and on every pull request. A newer
push to the same branch cancels the older run. The workflow only has read access to the
repository (`permissions: contents: read`).

| Job | What it proves |
|---|---|
| **Backend** (Python 3.12, PostgreSQL 15 service) | `pip install -r requirements-dev.txt` works from the pinned versions; `makemigrations --check` (no model change without a migration, the drift bug fixed in Task 0); **the whole pytest suite on PostgreSQL** with `DEBUG=false` (locally it runs on SQLite); the OpenAPI schema validates with zero warnings, and is uploaded as a build artifact |
| **Frontend** (Node 22) | `npm ci` from the lockfile, `npm run lint`, `npm test` (vitest), `npm run build` (which includes the TypeScript type-check) |
| **Docker Compose smoke test** (after both pass) | `docker compose up --build` with random throwaway secrets, then `.github/scripts/smoke_test.sh` checks the running stack through nginx |

The smoke test, step by step:
1. nginx serves the React app, also on a client-side route (`/subscriptions` falls back
   to `index.html`).
2. Django's collected static files are served by nginx (the shared volume works).
3. `/api/docs/` is reachable.
4. The API answers 401 without a token.
5. `seed_demo` runs inside the backend container (migrations ran on PostgreSQL), and
   login returns a JWT.
6. Transactions, forecast, anomalies, recurring payments and category suggestions all
   answer with real data (for example "NETFLIX.COM" is suggested as "Subscriptions").

**Why the Docker job matters:** Docker is not installed on my development machine, so the
Docker fixes from Task 0 had never run. The first CI run on 2026-12-21 was the first
time they were verified, and it passed. It was also the first run of the test suite on
PostgreSQL instead of SQLite.

**Secrets in CI:** none are stored. The backend job uses a throwaway `SECRET_KEY` that
includes the run id, and the Postgres service password only exists inside the job. The
Docker job generates random values with `openssl rand` into a `.env` that is discarded
with the runner.

A detail worth knowing: the smoke test fetches a page into a variable and *then* searches
it, instead of `curl … | grep -q …`. With `set -o pipefail`, `grep -q` exits at the first
match, curl gets a broken pipe and fails, and the step fails at random.

## 2. API documentation (drf-spectacular)

| URL | What |
|---|---|
| `/api/docs/` | Swagger UI: try every endpoint in the browser (*Authorize* with a JWT) |
| `/api/redoc/` | ReDoc: a readable reference |
| `/api/schema/` | the raw OpenAPI 3 schema (YAML, or JSON with `Accept: application/vnd.oai.openapi+json`) |

drf-spectacular reads the URL configuration, viewsets and serializers to generate the
schema, so the docs come from the same code that serves the API. Three things needed care:

1. **Custom endpoints return plain dicts.** The forecast, anomalies and recurring
   endpoints build their JSON in `dashboard.py`, so there is no serializer to read their
   shape from. Without help, `/api/transactions/recurring/` would have been documented as
   returning a *Transaction*, which is wrong, and the dashboard views would have been
   skipped. `transactions/schema.py` holds **documentation-only serializers** for these
   shapes, attached with `@extend_schema(responses=...)`.
2. **Hand-written docs drift.** So `tests/test_api_docs.py` calls each custom endpoint for
   the demo user and checks that the keys match the documented serializer at every level
   (including the first item of each list). Adding a field without documenting it fails a
   test. I checked that this test fails on a mismatch.
3. **The viewsets' `get_queryset()` needs a logged-in user**, so the generator could not
   tell the model (and therefore that `{id}` is an integer). A class-level
   `queryset = Model.objects.none()` gives it the model. Real requests still go through
   the per-user `get_queryset()`, and `.none()` could never leak data even if used.

The schema must generate with `--validate --fail-on-warn` (a test and a CI step). JWT
bearer auth is documented, and the schema is public: it describes the API and contains no
user data. Swagger UI and ReDoc load their JavaScript from a CDN (the drf-spectacular
default). Fully offline docs would need the `drf-spectacular-sidecar` package.

## 3. Architecture diagram

[docs/architecture.md](architecture.md) has two Mermaid diagrams (GitHub renders them):
the components (browser, Vite/nginx, Django apps, the pure `ml/` and `analytics/`
modules, the database), and one request end to end (login, an authenticated call, the
token refresh). Below them: why the code is split this way, and a table of what runs where
in development, Docker and CI.

## 4. How to run, verified from a fresh clone

The README's "How to Run" was rewritten from what I actually ran on 2026-12-21:

1. `git clone --branch feature/portfolio-extensions` from GitHub into an empty folder.
2. Backend: a Python 3.12 venv, `pip install -r requirements-dev.txt`, copy
   `.env.example` and put in a generated key, `migrate`, `seed_demo`. **214 passed.**
3. Frontend: `npm ci`, lint, **34 passed**, build OK.
4. The clone's own servers on the default ports. The frontend redirected to the login
   page (old tokens are signed with another key, which is correct), I logged in as
   demo / demo-pass-2026, and the dashboard showed the same totals and forecast as my
   working copy.

I called the venv's Python directly instead of activating the venv, and set the key with
`sed` instead of pasting it. The README says so. The Docker instructions match what the CI
Docker job runs.

Old README content that was wrong was fixed: the deployment steps said to edit secrets in
`docker-compose.yml` and to run migrations and `collectstatic` by hand (the entrypoint
does both), and the environment-variable table listed defaults that no longer exist (a
default `SECRET_KEY`, `DEBUG=0`).

## 5. Lint errors from upstream, fixed

`npm run lint` failed before Task 5. Two errors were in upstream code and blocked CI:
- **Dashboard.tsx**: the effect called `fetchTransactions` before it was declared, and
  the totals were extra state kept in sync by hand. Now the totals are computed from the
  list by a pure, tested `summarize()` (in cents, so `0.10 + 0.20` is exactly `0.30`),
  and the list is fetched in an effect keyed on a reload counter that ignores stale
  responses, the same pattern as the analytics panels. I checked in the browser that
  adding a transaction updates the totals.
- **Login.tsx**: an unused `catch (err)` variable.

## Tests added in this task

- `backend/tests/test_api_docs.py` (7): schema public and complete, JWT documented,
  custom response shapes documented, Swagger and ReDoc pages render, no generation
  warnings, documented shapes = real responses.
- `frontend/src/summary.test.ts` (2).
