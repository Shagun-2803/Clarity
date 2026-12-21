# Clarity 💰

> ## Based on KESHABWI/Clarity
>
> This repository is a fork of **[KESHABWI/Clarity](https://github.com/KESHABWI/Clarity)**,
> licensed under the Apache License 2.0 (see [LICENSE](LICENSE)). The original
> project and its authors deserve credit for the app's foundation; files I changed
> are listed below and in the git history of the `feature/portfolio-extensions` branch.
>
> ### What I added
>
> - **Security fixes**: secrets and settings now come from the environment
>   (the committed `SECRET_KEY` is refused); a user can no longer attach, or read the
>   name of, another user's category; amounts must be positive.
> - **Runs out of the box**: `USE_SQLITE=true` for local development, pinned
>   dependencies on Python 3.12, a Vite dev proxy for `/api`, the missing migration
>   committed, Docker fixes (Node 22 build, LF line endings, secrets from `.env`, static files).
> - **More security fixes found by tests**: Django's password validators now apply
>   to the register API; the `?category=` filter no longer reveals which category ids exist.
> - **Demo data**: `python manage.py seed_demo` creates a `demo` user with ~6 months of
>   realistic, reproducible transactions (recurring bills, weekly class, outliers).
> - **Category suggestions (replaces the old, non-working "AI suggestions")**: a
>   multinomial Naive Bayes classifier written from scratch (tokenizer, Laplace smoothing,
>   log-probabilities), trained per user on their own transactions, so corrections count
>   immediately. `POST /api/transactions/suggest-category/` returns the top 3 with
>   probabilities; the add-transaction form shows them. 95.3% accuracy / 97.1% top-3 on
>   held-out synthetic data vs a 24.5% baseline (`python manage.py evaluate_classifier`).
> - **Spending forecast**: `GET /api/dashboard/forecast/` forecasts this month's spending
>   per category with Holt's exponential smoothing (written by hand) from completed months,
>   with a rolling backtest. On held-out synthetic data its average miss is 31% smaller than
>   "same as last month" (`python manage.py evaluate_analytics`). Shown on the dashboard as
>   a hand-drawn SVG chart with a per-category table.
> - **Unusual transactions**: `GET /api/dashboard/anomalies/` flags expenses that are
>   unusual for their category with a robust z-score (median and MAD of log amounts, with
>   a fallback when MAD = 0, and categories with too little data skipped and reported).
>   Precision 0.35 / recall 0.77 on planted outliers; the docs explain the false positives.
> - **Subscriptions page**: `GET /api/transactions/recurring/` finds recurring payments by
>   grouping descriptions by merchant and checking that the gaps between payments are
>   regular (median gap near 7, 14, 30 or 365 days, and most gaps on schedule, tolerating a
>   missed payment). Each series has its period, monthly cost and next expected date.
>   Precision 0.93 / recall 0.93 on noisy held-out data vs 0.27 precision without the gap
>   test (`python manage.py evaluate_recurring`).
> - **CI and API docs**: GitHub Actions runs the backend tests on PostgreSQL, a
>   missing-migrations check, frontend lint/tests/build, and a Docker Compose smoke test
>   through nginx. OpenAPI docs at `/api/docs/` (drf-spectacular), with a test that the
>   documented response shapes match the real responses. Upstream lint errors fixed.
> - **Tests**: 214 pytest-django tests (auth and JWT, CRUD, per-user isolation, settings,
>   migrations, demo data, classifier, forecast, anomaly and recurring-payment maths and
>   APIs, API docs) and 34 vitest tests.
> - **Docs**: [docs/task0-fixes.md](docs/task0-fixes.md),
>   [docs/seed-and-tests.md](docs/seed-and-tests.md),
>   [docs/category-classifier.md](docs/category-classifier.md),
>   [docs/forecast-and-anomalies.md](docs/forecast-and-anomalies.md),
>   [docs/recurring-payments.md](docs/recurring-payments.md),
>   [docs/ci-and-api-docs.md](docs/ci-and-api-docs.md) and
>   [docs/architecture.md](docs/architecture.md) explain every change.
>
> **AI-assistance disclosure:** I built these changes with the help of an AI coding
> assistant (Claude Code). I review every change before it is merged, and each
> one is tested and explained in `docs/`.

Clarity is a modern, AI-powered financial management application designed to help users track expenses and income effortlessly. It provides a clean and intuitive interface for managing personal finances, with secure authentication, real-time transaction tracking, and intelligent expense categorization.

## 🚀 Tech Stack

### Frontend

- **Framework**: React 19 with TypeScript
- **Build Tool**: Vite 7
- **Styling**: TailwindCSS 4
- **Routing**: React Router DOM
- **HTTP Client**: Axios
- **Deployment**: Nginx (Docker)

### Backend

- **Framework**: Django REST Framework (DRF)
- **Authentication**: JWT (djangorestframework-simplejwt)
- **Database**: PostgreSQL 15
- **WSGI Server**: Gunicorn
- **CORS**: django-cors-headers
- **Filtering**: django-filter

### Infrastructure

- **Containerization**: Docker & Docker Compose
- **Database**: PostgreSQL 15 Alpine
- **Web Server**: Nginx
- **Environment Management**: python-dotenv

## ✨ Features

- 🔐 **Secure Authentication**: User registration and login using JWT tokens
- 📊 **Dashboard**: Real-time overview of total balance, income, and expenses
- 💸 **Transaction Management**: Add, view, and manage income/expense transactions
- 🏷️ **Smart Categorization**: Organize transactions by customizable categories
- 🤖 **Category Suggestions**: a per-user Naive Bayes classifier suggests the top 3 categories as you type (no external AI service)
- 📈 **Spending Forecast**: this month's expected spending per category (Holt's exponential smoothing), with a backtest against "same as last month"
- 🚩 **Unusual Transactions**: expenses that are out of character for their category (robust z-score)
- 🔁 **Subscriptions**: recurring bills, subscriptions and income detected automatically, with monthly cost and next expected date
- 📱 **Responsive Design**: Beautiful UI built with TailwindCSS for all devices
- 🐳 **Docker Ready**: Fully containerized for easy deployment
- 🔄 **Real-time Updates**: Instant balance and transaction updates

## 🛠️ How to Run

Verified on 2026-12-21 from a fresh `git clone` of this branch on Windows 11 (Python 3.12.10,
Node 24): each local-development step below was run in order (calling the venv's Python
directly instead of activating it), all tests passed, and the demo login worked in a
browser. CI runs the same backend and frontend steps on Linux on every push.

### Option 1: Local development (no Docker, no database server)

Needs **Python 3.12** and **Node.js 20.19+ or 22.12+**. Local development uses SQLite
(`USE_SQLITE=true`), so there is nothing else to install.

**Backend** (terminal 1):

```bash
git clone https://github.com/Shagun-2803/Clarity.git
cd Clarity/backend
python3.12 -m venv venv                 # Windows: py -3.12 -m venv venv
source venv/bin/activate                # Windows (PowerShell): venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt     # app + test tools
cp .env.example .env                    # Windows: Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(50))"
#   ^ paste the output into backend/.env as SECRET_KEY=...
python manage.py migrate
python manage.py seed_demo              # demo user: demo / demo-pass-2026
python manage.py runserver              # http://127.0.0.1:8000
```

**Frontend** (terminal 2):

```bash
cd Clarity/frontend
npm ci
npm run dev                             # http://localhost:5173
```

Open http://localhost:5173 and log in as **demo / demo-pass-2026**. The Vite dev server
proxies `/api` to `http://127.0.0.1:8000` (set `API_PROXY_TARGET` to change it).

**API docs:** http://127.0.0.1:8000/api/docs/ (Swagger UI; log in with
`POST /api/auth/login/`, then paste the `access` token into *Authorize*) or `/api/redoc/`.

**Tests and checks** (the same as CI):

```bash
cd backend && pytest                                   # 214 tests
python manage.py makemigrations --check --dry-run      # models and migrations agree
python manage.py spectacular --validate --fail-on-warn --file openapi.yml
cd ../frontend && npm run lint && npm test && npm run build   # 34 tests
```

**Evaluations** behind the numbers in `docs/` (deterministic, a few seconds each):

```bash
python manage.py evaluate_classifier
python manage.py evaluate_analytics
python manage.py evaluate_recurring
```

### Option 2: Docker Compose (PostgreSQL, gunicorn, nginx)

Needs Docker with Compose v2. This is the setup the CI "Docker Compose smoke test" job
starts and tests on every push (`.github/scripts/smoke_test.sh`).

```bash
cp .env.example .env        # then set SECRET_KEY and POSTGRES_PASSWORD (compose refuses to start without them)
docker compose up --build   # http://localhost (nginx serves the app and proxies /api)
docker compose exec backend python manage.py seed_demo    # optional demo data
docker compose exec backend python manage.py createsuperuser   # optional, for /admin/
docker compose down         # add -v to also delete the database volume
```

Migrations and `collectstatic` run automatically when the backend container starts.

## 🏗️ Architecture

See [docs/architecture.md](docs/architecture.md) for the Mermaid component and request
diagrams. In short: React talks to Django REST Framework over JSON with JWT auth; every
query is scoped to the logged-in user; the classifier and analytics are pure-Python
modules (`transactions/ml/`, `transactions/analytics/`) with their own unit tests, called
per request by thin database glue.

## 📡 API Documentation

Interactive, always-current docs are generated from the code with drf-spectacular:
**`/api/docs/`** (Swagger UI), `/api/redoc/`, and the raw OpenAPI 3 schema at `/api/schema/`
(CI also uploads it as the `openapi-schema` artifact). The older Postman collection
`backend/clarity_api_collection.json` from upstream does not cover the new endpoints.

### Key Endpoints

#### Authentication

- `POST /api/auth/register/` - Register a new user
- `POST /api/auth/login/` - Login and obtain JWT tokens
- `POST /api/auth/token/refresh/` - Refresh access token

#### Transactions

- `GET /api/transactions/` - List all user transactions
- `POST /api/transactions/` - Create a new transaction
- `GET /api/transactions/{id}/` - Retrieve a specific transaction
- `PUT /api/transactions/{id}/` - Update a transaction
- `DELETE /api/transactions/{id}/` - Delete a transaction
- `POST /api/transactions/suggest-category/` - Top 3 category suggestions for a description
- `GET /api/transactions/recurring/` - Detected recurring payments with next expected dates

#### Categories

- `GET /api/categories/` - List all categories
- `POST /api/categories/` - Create a new category

#### Dashboard

- `GET /api/dashboard/forecast/` - This month's spending forecast per category, with a backtest
- `GET /api/dashboard/anomalies/` - Expenses that are unusual for their category

(The balance, income and expense cards are computed in the browser from `GET /api/transactions/`;
an earlier version of this README listed a `/api/dashboard/summary/` endpoint that does not exist.)

## 🗂️ Project Structure

```
Clarity/
├── .github/
│   ├── workflows/ci.yml       # CI: backend (PostgreSQL), frontend, Docker smoke test
│   └── scripts/smoke_test.sh  # end-to-end checks against the running compose stack
├── backend/
│   ├── core/                  # settings (env-driven), URLs, API docs routes
│   ├── users/                 # registration (with password validation)
│   ├── transactions/
│   │   ├── ml/                # Naive Bayes classifier + evaluation metrics (pure)
│   │   ├── analytics/         # forecast, anomalies, monthly series, recurring (pure)
│   │   ├── management/commands/  # seed_demo, evaluate_* commands
│   │   ├── dashboard.py       # analytics glue: user's rows in, JSON out
│   │   ├── suggestions.py     # classifier glue
│   │   ├── schema.py          # OpenAPI shapes of the custom endpoints
│   │   └── demo_data.py       # reproducible synthetic data generator (pure)
│   ├── tests/                 # pytest-django suite
│   ├── Dockerfile, entrypoint.sh
│   └── requirements.txt, requirements-dev.txt
├── frontend/
│   ├── src/
│   │   ├── api/               # axios client with JWT refresh
│   │   ├── components/        # forms, lists, ForecastChart (SVG), NavBar, ...
│   │   ├── pages/             # Login, Register, Dashboard, Subscriptions
│   │   └── *.ts               # pure helpers with *.test.ts (vitest)
│   ├── nginx/nginx.conf, Dockerfile
├── docs/                      # one document per task + architecture
└── docker-compose.yml
```

## 🚢 Deployment

The Docker Compose setup above is production-shaped (DEBUG off, gunicorn, nginx,
PostgreSQL, secrets from `.env`). For a real deployment also put it behind HTTPS, set
`ALLOWED_HOSTS` and `CORS_ALLOWED_ORIGINS` to your domain, and back up the
`postgres_data` volume.

### Environment Variables

Read by `backend/core/settings.py` (from the environment, or `backend/.env` locally).

| Variable | Meaning | Default |
| --- | --- | --- |
| `SECRET_KEY` | Signs sessions and JWTs. **Required when `DEBUG` is off**; the key leaked in upstream history is refused | none (dev-only fallback when `DEBUG=true`) |
| `DEBUG` | Django debug mode | `false` |
| `USE_SQLITE` | Use `backend/db.sqlite3` instead of PostgreSQL | `false` |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | PostgreSQL connection | `clarity_db`, `postgres`, empty, `localhost`, `5432` |
| `ALLOWED_HOSTS` | Comma-separated host names | `localhost,127.0.0.1` |
| `CORS_ALLOWED_ORIGINS` | Comma-separated origins | `http://localhost:5173,http://127.0.0.1:5173` |
| `DEMO_PASSWORD` | Password for `seed_demo` | `demo-pass-2026` |
| `DATABASE` | `postgres` makes the Docker entrypoint wait for the database | unset |

The root `.env` used by Docker Compose holds `SECRET_KEY` and `POSTGRES_PASSWORD`.

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with Django REST Framework and React
- Styled with TailwindCSS
- Containerized with Docker
