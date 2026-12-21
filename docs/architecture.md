# Architecture

## Components

```mermaid
flowchart LR
    user(["Browser"])

    subgraph FE["frontend/ (React 19 + TypeScript, Vite)"]
        pages["pages: Login, Register,<br/>Dashboard, Subscriptions"]
        comps["components: TransactionForm,<br/>ForecastChart, AnomalyList, ..."]
        apiclient["api/api.ts (axios)<br/>adds the JWT, refreshes it once on 401"]
        pages --> comps --> apiclient
    end

    subgraph EDGE["In front of Django"]
        vite["Vite dev server :5173<br/>proxies /api (development)"]
        nginx["nginx :80<br/>serves the React build + /static,<br/>proxies /api and /admin (Docker)"]
    end

    subgraph BE["backend/ (Django 5.2 + DRF, gunicorn in Docker)"]
        auth["users app<br/>register (password validators),<br/>JWT login / refresh (simplejwt)"]
        views["transactions app: views<br/>CRUD, suggest-category, recurring,<br/>dashboard/forecast, dashboard/anomalies"]
        sec["per-user querysets,<br/>OwnCategoryField, TransactionFilter"]
        glue["suggestions.py, dashboard.py<br/>load the user's rows, shape JSON"]
        subgraph PURE["pure Python: no Django, unit-tested"]
            nb["ml/naive_bayes.py<br/>multinomial Naive Bayes"]
            an["analytics/<br/>forecast.py (Holt), anomalies.py (MAD),<br/>monthly.py, recurring.py"]
        end
        docs["drf-spectacular<br/>/api/schema/, /api/docs/, /api/redoc/"]
        views --> sec
        views --> glue --> nb
        glue --> an
    end

    db[("PostgreSQL 15<br/>(SQLite with USE_SQLITE=true)")]

    user --> pages
    apiclient -- "JSON + Authorization: Bearer" --> vite
    apiclient --> nginx
    vite --> auth
    vite --> views
    nginx --> auth
    nginx --> views
    auth --> db
    sec --> db
    glue --> db
```

**Why it is split like this**

- **The maths has no Django in it.** `ml/` and `analytics/` take plain lists and return
  plain dicts. They are tested with hand-made numbers, and the database code
  (`suggestions.py`, `dashboard.py`) only loads rows and shapes JSON. A bug is either in
  the algorithm or in the plumbing, and each has its own tests.
- **Per-user isolation in one place per resource.** Every viewset filters by
  `request.user` in `get_queryset()`, so another user's object is a 404, not a 403
  (that would confirm it exists). Foreign keys in input go through `OwnCategoryField`, and
  filters through `TransactionFilter`, both scoped the same way.
- **No model files, no background jobs.** The classifier is trained and the analytics are
  computed per request from the user's own rows. With hundreds of rows per user that takes
  milliseconds, and a correction or new transaction is reflected on the very next request.
  At scale this would move to a per-user cache invalidated on writes.

## A request, end to end

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser (React)
    participant N as nginx / Vite proxy
    participant D as Django + DRF
    participant P as PostgreSQL

    B->>N: POST /api/auth/login/ {username, password}
    N->>D: forward
    D->>P: check user and password hash
    D-->>B: {access (60 min), refresh (1 day)}
    B->>N: GET /api/dashboard/forecast/<br/>Authorization: Bearer access
    N->>D: forward
    D->>D: JWTAuthentication sets request.user
    D->>P: this user's EXPENSE rows only
    D->>D: monthly_series, then Holt per category, then backtest
    D-->>B: 200 {month, categories, total, backtest}
    Note over B,D: When the access token expires: 401, then api.ts calls<br/>/api/auth/token/refresh/ once and retries.<br/>If that fails too, the user is sent to /login.
```

## Where things run

| | Local development | Docker Compose | CI (GitHub Actions) |
|---|---|---|---|
| Frontend | `npm run dev` (Vite, :5173) | nginx serves the build (:80) | lint, vitest, build |
| Backend | `manage.py runserver` (:8000) | gunicorn | pytest, migrations check, schema check |
| Database | SQLite (`USE_SQLITE=true`) | PostgreSQL 15 | PostgreSQL 15 service |
| Settings | `backend/.env` | root `.env` (secrets) + compose env | workflow env |

The Docker job in CI starts the full compose stack and runs
`.github/scripts/smoke_test.sh` against it through nginx.
