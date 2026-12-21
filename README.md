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
> - **Tests**: 207 pytest-django tests (auth and JWT, CRUD, per-user isolation, settings,
>   migrations, demo data, classifier, forecast, anomaly and recurring-payment maths and
>   APIs) and 32 vitest tests.
> - **Docs**: [docs/task0-fixes.md](docs/task0-fixes.md),
>   [docs/seed-and-tests.md](docs/seed-and-tests.md),
>   [docs/category-classifier.md](docs/category-classifier.md),
>   [docs/forecast-and-anomalies.md](docs/forecast-and-anomalies.md) and
>   [docs/recurring-payments.md](docs/recurring-payments.md) explain every change.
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

## 🛠️ Setup Instructions

### Option 1: Docker Setup (Recommended)

The easiest way to run Clarity is using Docker Compose, which sets up the entire stack (PostgreSQL, Django backend, React frontend) with a single command.

#### Prerequisites

- Docker
- Docker Compose

#### Steps

1. **Clone the repository:**

   ```bash
   git clone <repository-url>
   cd Clarity
   ```

2. **Configure environment variables:**

   Copy `.env.example` to `.env` in the repository root and set `SECRET_KEY` and
   `POSTGRES_PASSWORD`. Compose refuses to start without them.

3. **Build and run the containers:**

   ```bash
   docker-compose up --build
   ```

4. **Access the application:**
   - Frontend: `http://localhost`
   - Backend API: `http://localhost/api/`

5. **Create a superuser (optional):**

   ```bash
   docker-compose exec backend python manage.py createsuperuser
   ```

6. **Stop the application:**
   ```bash
   docker-compose down
   ```

### Option 2: Local Development Setup

#### Prerequisites

- Python 3.12
- Node.js 20.19+ or 22.12+
- No database server needed: local development uses SQLite (`USE_SQLITE=true`)

#### Backend Setup

1. **Navigate to the backend directory:**

   ```bash
   cd backend
   ```

2. **Create and activate a virtual environment:**

   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**

   ```bash
   pip install -r requirements-dev.txt   # app + test tools
   ```

4. **Configure environment variables:**

   Copy `backend/.env.example` to `backend/.env` and set your own `SECRET_KEY`.
   It defaults to `DEBUG=true` and `USE_SQLITE=true`.

5. **Run database migrations:**

   ```bash
   python manage.py migrate
   ```

6. **Load demo data (optional):**

   ```bash
   python manage.py seed_demo   # user: demo / password: demo-pass-2026
   ```

7. **Create a superuser:**

   ```bash
   python manage.py createsuperuser
   ```

8. **Start the development server:**
   ```bash
   python manage.py runserver
   ```
   The backend will run at `http://127.0.0.1:8000/`

#### Frontend Setup

1. **Navigate to the frontend directory:**

   ```bash
   cd frontend
   ```

2. **Install dependencies:**

   ```bash
   npm install
   ```

3. **API endpoint:**

   The Vite dev server proxies `/api` to `http://127.0.0.1:8000`. Set
   `API_PROXY_TARGET` if your backend runs elsewhere.

4. **Start the development server:**
   ```bash
   npm run dev
   ```
   The frontend will run at `http://localhost:5173/`

## 📡 API Documentation

An API collection is available for testing. Import `backend/clarity_api_collection.json` into Postman or Insomnia to explore all available endpoints.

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
├── backend/                 # Django backend
│   ├── core/               # Project settings
│   ├── transactions/       # Transaction app
│   ├── users/              # User authentication app
│   ├── Dockerfile          # Backend Docker configuration
│   ├── entrypoint.sh       # Docker entrypoint script
│   └── requirements.txt    # Python dependencies
├── frontend/               # React frontend
│   ├── src/
│   │   ├── api/           # API client configuration
│   │   ├── components/    # React components
│   │   ├── pages/         # Page components
│   │   └── App.tsx        # Main app component
│   ├── nginx/             # Nginx configuration
│   ├── Dockerfile         # Frontend Docker configuration
│   └── package.json       # Node dependencies
├── docker-compose.yml     # Docker Compose configuration
└── README.md             # This file
```

## 🚢 Deployment

### Using Docker Compose (Production)

1. **Update environment variables** in `docker-compose.yml`:
   - Set `DEBUG=0`
   - Use a strong `SECRET_KEY`
   - Update database credentials
   - Configure `CORS_ALLOWED_ORIGINS` with your domain

2. **Build and deploy:**

   ```bash
   docker-compose up -d --build
   ```

3. **Collect static files:**

   ```bash
   docker-compose exec backend python manage.py collectstatic --noinput
   ```

4. **Run migrations:**
   ```bash
   docker-compose exec backend python manage.py migrate
   ```

### Environment Variables

| Variable               | Description          | Default            |
| ---------------------- | -------------------- | ------------------ |
| `DEBUG`                | Django debug mode    | `0`                |
| `SECRET_KEY`           | Django secret key    | `changeme_in_prod` |
| `DATABASE`             | Database type        | `postgres`         |
| `DB_NAME`              | Database name        | `clarity_db`       |
| `DB_USER`              | Database user        | `postgres`         |
| `DB_PASSWORD`          | Database password    | `password`         |
| `DB_HOST`              | Database host        | `db`               |
| `DB_PORT`              | Database port        | `5432`             |
| `CORS_ALLOWED_ORIGINS` | Allowed CORS origins | `http://localhost` |

## 🤝 Contributing

Contributions are welcome! Please feel free to submit a Pull Request.

## 📄 License

This project is licensed under the Apache License 2.0 - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- Built with Django REST Framework and React
- Styled with TailwindCSS
- Containerized with Docker
