# Task 0: Making Clarity run, and fixing what was broken

This page covers every bug I fixed before adding new features: what was wrong,
why it mattered, how I fixed it, and how I proved it with a test. Each fix is its
own commit on `feature/portfolio-extensions`. Each one started with a test that
failed and ended with that test passing.

## How to run it locally (no Docker, no PostgreSQL)

```powershell
cd backend
py -3.12 -m venv venv
.\venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env        # then put a random value in SECRET_KEY
.\venv\Scripts\python manage.py migrate
.\venv\Scripts\python -m pytest          # backend tests
.\venv\Scripts\python manage.py runserver 127.0.0.1:8000
```

```powershell
cd frontend
npm ci
npm test            # frontend tests (vitest)
npm run dev         # http://localhost:5173
```

---

## 1. Secrets and settings were hard-coded (security)

**What was wrong.** `core/settings.py` contained a fixed `SECRET_KEY`, `DEBUG = True`
and `ALLOWED_HOSTS = ['*']`. `docker-compose.yml` set `SECRET_KEY` and `DEBUG`
through the environment, but the settings never read those variables.

**Why it matters.** Django signs JWTs with `SECRET_KEY` (HS256 is a symmetric
HMAC). That key is public in the upstream git history, so anyone could forge a
valid access token for any user id, without a password. `DEBUG = True` in
production also leaks stack traces and settings.

**Fix.** Every setting now comes from environment variables. In local
development, `python-dotenv` loads them from `backend/.env`. Variables that are
already set in the real environment win (`override=False`), so Docker and CI
always take priority over a stray `.env`.

- `DEBUG` defaults to **off**.
- If `SECRET_KEY` is missing and `DEBUG` is off, startup fails with
  `ImproperlyConfigured`. A clear crash is better than silently running with a
  guessable key.
- If you explicitly turn on `DEBUG`, a clearly labelled development-only key
  is used.
- The leaked key is refused, even if someone copies it into `.env`.
- `USE_SQLITE=true` selects a SQLite file. Otherwise PostgreSQL is used,
  configured by `DB_*` variables.
- `ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` are comma-separated lists.

**Test.** `tests/test_settings.py` loads the settings in a **fresh Python
process** for each case, because Django reads settings once per process. Every
variable the settings read is set to `""` in that process, so a developer's own
`.env` can't change the result. Setting `""` works because python-dotenv never
overrides a variable that already exists.

**Note.** Rotating a leaked key isn't enough when the key is in git history:
you have to stop using it. That's why the code refuses it outright.

## 2. Migration drift (database)

**What was wrong.** `0001_initial.py` created `AutoField` ids, but settings use
`DEFAULT_AUTO_FIELD = BigAutoField`. Django therefore thought a migration was
missing. The Docker entrypoint ran `makemigrations` on every start, so the
container quietly generated its own `0002` migration that nobody had reviewed.

**Fix.** I committed the migration (`0002_bigautofield_ids`) and changed the
entrypoint to only run `migrate`. Migrations are code: they should be reviewed
and committed, never generated at deploy time.

**Test.** `tests/test_migrations.py` runs `makemigrations --check --dry-run` and
fails if models and migrations ever disagree again.

## 3. One user could use and read another user's categories (security)

**What was wrong.** List, edit and delete were already scoped to `request.user`.
The *category* field on a transaction was not: DRF's default
`PrimaryKeyRelatedField` looks ids up in `Category.objects.all()`. I proved it
with a script. As user *bob* I created a transaction with *alice's* category id,
and the response contained `"category_name": "Alice-private-therapy"`.

**Why it matters.** This is an **IDOR** (insecure direct object reference):
someone could walk through ids 1, 2, 3, … and read every user's category names,
and attach their own data to other users' objects.

**Fix.** A small `OwnCategoryField` overrides `get_queryset()` to return only
the requesting user's categories. A foreign id now gives the same 400 error
(`Invalid pk … object does not exist`) as an id that doesn't exist, so the API
doesn't even reveal whether that id exists.

**Tests.** `tests/test_transaction_security.py`: creating with a foreign
category → 400, and the name isn't in the response. Patching your own
transaction into a foreign category → 400, and the database is unchanged. Your
own category, or no category, still works.

## 4. Negative and zero amounts were accepted (validation)

**What was wrong.** `amount = -50` was saved. Direction is already stored in
`transaction_type` (INCOME/EXPENSE), so a negative expense would *add* to the
balance on the dashboard.

**Fix.** `MinValueValidator(Decimal("0.01"))` on the model field. I put it on the
model rather than only the serializer so that every entry point enforces it: the
DRF serializer picks up model validators automatically, and so does the Django
admin. Migration `0003_positive_amount` records the change. It's a validator
only, so the database schema doesn't change.

**Tests.** `tests/test_transaction_validation.py`: `0`, `0.00`, `-50`, `-0.01` →
400; `0.01` → 201.

## 5. The frontend couldn't reach the API in development

**What was wrong.** The React app calls relative URLs (`/api/...`). In Docker,
nginx forwards `/api` to Django. But with `npm run dev` on port 5173, nothing
forwarded them, so every request hit Vite itself and got a 404.

**Fix.** I added a `server.proxy` entry in `vite.config.ts`. The browser sees a
single origin (`localhost:5173`), so no CORS setup is needed in development
either. That matches how nginx works in production.

**Verification.** This is configuration, not logic, so there's no unit test.
I verified it end to end instead: a wrong password gives 401 through :5173, and
login, create and list transactions work through :5173 and in the browser.

## 6. The API client crashed on network errors and hid login errors

**What was wrong**, in the axios response interceptor:

1. If the server is down, axios gives an error with **no `response`**, so
   `error.response.status` threw a `TypeError` and the real error was lost.
2. A wrong password returns 401 from `/auth/login/`. The interceptor treated
   every 401 as "access token expired" and redirected to `/login`. That reloaded
   the page and erased the "Invalid credentials" message.

**Fix.** I extracted the handler into an exported function
`handleResponseError`. It now (a) passes errors without a response straight
through, (b) never tries to refresh on the auth endpoints themselves, and
(c) refreshes at most once per request (`_retry` flag) to avoid an infinite
loop.

**Tests.** `frontend/src/api/api.test.ts` (vitest, plain Node with a fake
`localStorage`/`window`). To make the red step real, I first extracted the
function **without changing its behavior**. The tests failed for the right
reasons (a `TypeError`, and an unwanted redirect), and then the fix made them
pass.

## 7. Docker problems

These are configuration fixes. **Docker isn't installed on my development
machine, so I haven't run them locally yet.** The CI workflow in Task 5 will
check them.

| Problem | Fix |
|---|---|
| `entrypoint.sh` was checked out with CRLF line endings on Windows (`core.autocrlf=true`), so Linux fails with `bash\r: not found` | `.gitattributes`: `*.sh text eol=lf` |
| Frontend build stage used Node 18; Vite 7 needs Node 20.19+ or 22.12+ | `node:22-alpine`, `npm ci` |
| Backend image was Python 3.11 while unpinned `pip install django` picks Django 6 locally (needs 3.12) | pinned requirements (Django 5.2 LTS) + `python:3.12-slim` |
| Secrets hard-coded in `docker-compose.yml` | read from a gitignored root `.env`; compose stops with a message if missing (`${VAR:?message}`) |
| Static volume mounted at `/app/static`, but `collectstatic` writes `/app/staticfiles` → admin had no CSS | mount `/app/staticfiles` |

## Known issues I did not fix in Task 0

- `npm run lint` reports 4 errors and 2 warnings in pre-existing code (unused
  `err` variables, and a hook that references a function before it's declared).
  The suggestion code is replaced in Task 2, and lint becomes a CI gate in Task 5.
- The README advertised "AI-powered suggestions" and `GET /api/dashboard/summary/`,
  and **neither exists** in the backend. The form's call to
  `/api/transactions/suggest-category/` returns 405. Task 2 replaces it with a
  real classifier.
- `category_name` is left out of the JSON (not `null`) when a transaction has no
  category. The frontend handles that, but it's an inconsistent API contract.
