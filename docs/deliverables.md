# Deliverables

My extensions to [KESHABWI/Clarity](https://github.com/KESHABWI/Clarity), on the branch
`feature/portfolio-extensions` of my fork. Built with an AI coding assistant (Claude
Code); every change is tested and explained in `docs/` (see the README disclosure).

| Task | What | Doc |
|---|---|---|
| 0 | Make it run; security and correctness fixes | [task0-fixes.md](task0-fixes.md) |
| 1 | `seed_demo` command; pytest-django suite (auth, CRUD, per-user isolation) | [seed-and-tests.md](seed-and-tests.md) |
| 2 | Naive Bayes category suggestions, written from scratch | [category-classifier.md](category-classifier.md) |
| 3 | Spending forecast (Holt) and unusual transactions (robust z-score) | [forecast-and-anomalies.md](forecast-and-anomalies.md) |
| 4 | Recurring-payment detection and the Subscriptions page | [recurring-payments.md](recurring-payments.md) |
| 5 | CI, OpenAPI docs, architecture diagrams, verified how-to-run | [ci-and-api-docs.md](ci-and-api-docs.md), [architecture.md](architecture.md) |

**In numbers:** 49 commits, 101 files (7,400+ lines added), 214 backend tests and 34
frontend tests, three CI jobs (backend on PostgreSQL, frontend, Docker Compose smoke
test).

---

## (a) Every file changed or added

Compared with the fork point (`9eef9ce`, upstream's "Readme Updated").
**A** = added, **M** = modified.

### Repository root and CI

| | File | Why |
|---|---|---|
| A | `.env.example` | Secrets for Docker Compose (`SECRET_KEY`, `POSTGRES_PASSWORD`), no real values |
| A | `.gitattributes` | Forces LF endings on `*.sh`, so `entrypoint.sh` runs in Linux containers after a Windows checkout |
| M | `.gitignore` | Ignore local `.env`, SQLite file, coverage and build output |
| M | `README.md` | "Based on KESHABWI/Clarity" + "What I added" + AI disclosure; verified How to Run; API docs; corrected deployment and environment-variable sections |
| M | `docker-compose.yml` | Secrets from `.env` (compose refuses to start without them), `DEBUG=false`, static-files volume, no dev-only `command` override |
| A | `.github/workflows/ci.yml` | CI: backend tests on PostgreSQL + migration and schema checks; frontend lint/test/build; Docker Compose smoke test |
| A | `.github/scripts/smoke_test.sh` | End-to-end checks of the running compose stack through nginx |

### Backend: configuration and Docker

| | File | Why |
|---|---|---|
| M | `backend/core/settings.py` | Settings from the environment (`.env`); `DEBUG` off by default; `SECRET_KEY` required in production and the leaked key refused; `USE_SQLITE`; host/CORS lists; drf-spectacular |
| M | `backend/core/urls.py` | `/api/schema/`, `/api/docs/`, `/api/redoc/` |
| A | `backend/.env.example` | Local development settings (SQLite, `DEBUG=true`) |
| M | `backend/requirements.txt` | Pinned versions (Django 5.2 LTS etc.) + drf-spectacular |
| A | `backend/requirements-dev.txt` | pytest, pytest-django |
| A | `backend/pytest.ini` | pytest-django configuration |
| M | `backend/Dockerfile` | Python 3.12 base image |
| M | `backend/entrypoint.sh` | No longer runs `makemigrations` at deploy time (only `migrate`) |

### Backend: application code

| | File | Why |
|---|---|---|
| M | `backend/transactions/models.py` | Amount must be ≥ 0.01 |
| A | `backend/transactions/migrations/0002_bigautofield_ids.py` | Committed the migration upstream was missing (model/migration drift) |
| A | `backend/transactions/migrations/0003_positive_amount.py` | The positive-amount validator |
| M | `backend/transactions/serializers.py` | `OwnCategoryField` (a category id must be your own), `category_name` read-only, suggest-category input |
| A | `backend/transactions/filters.py` | `?category=` filter limited to your own categories (no id-existence leak) |
| M | `backend/transactions/views.py` | `suggest-category` and `recurring` actions, forecast and anomalies views, schema annotations |
| M | `backend/transactions/urls.py` | Dashboard routes |
| M | `backend/users/serializers.py` | Django's password validators now apply on register |
| A | `backend/transactions/ml/__init__.py` | Package |
| A | `backend/transactions/ml/naive_bayes.py` | Tokenizer and multinomial Naive Bayes (Laplace smoothing, log space, softmax), pure |
| A | `backend/transactions/ml/evaluation.py` | Accuracy, top-k, confusion matrix, per-class metrics, chronological split, prequential, pure |
| A | `backend/transactions/suggestions.py` | Trains the user's model per request and returns the top 3 |
| A | `backend/transactions/analytics/__init__.py` | Package |
| A | `backend/transactions/analytics/forecast.py` | Holt's method, grid search, rolling backtest, MAE, pure |
| A | `backend/transactions/analytics/anomalies.py` | Median, MAD, robust z-score with MeanAD fallback, per-group detection, pure |
| A | `backend/transactions/analytics/monthly.py` | Complete-month series with zero filling, pure |
| A | `backend/transactions/analytics/recurring.py` | Merchant grouping, gap-regularity test, next date, status, pure |
| A | `backend/transactions/dashboard.py` | Loads the user's rows, calls the analytics, shapes JSON; holds the settings chosen on dev seeds |
| A | `backend/transactions/schema.py` | Documentation-only serializers for the custom endpoints' OpenAPI shapes |
| A | `backend/transactions/demo_data.py` | Reproducible synthetic data generator (bills, weekly class, noisy merchants, planted outliers), pure |
| A | `backend/transactions/management/__init__.py`, `commands/__init__.py` | Packages |
| A | `backend/transactions/management/commands/seed_demo.py` | Creates or resets the `demo` user's data |
| A | `backend/transactions/management/commands/evaluate_classifier.py` | Dev/test evaluation of the classifier |
| A | `backend/transactions/management/commands/evaluate_analytics.py` | Dev/test evaluation of forecast and anomalies |
| A | `backend/transactions/management/commands/evaluate_recurring.py` | Dev/test evaluation of recurring detection (clean and noisy) |

### Backend: tests (all new)

| File | Covers |
|---|---|
| `tests/__init__.py`, `tests/conftest.py` | Fixtures (alice, bob, authenticated clients) and fast password hashing for tests |
| `test_settings.py` | Env-driven settings, leaked key refused, `DEBUG` default |
| `test_migrations.py` | No model change without a migration |
| `test_auth.py` | Register (incl. password validation), JWT login and refresh |
| `test_crud.py` | Transaction and category CRUD |
| `test_isolation.py`, `test_transaction_security.py` | A user can't see, change or reference another user's data, or learn which ids exist |
| `test_transaction_validation.py` | Positive amounts and other input rules |
| `test_demo_data.py`, `test_seed_demo.py` | Generator determinism and content; the command's safety (atomic, refuses staff accounts) |
| `test_naive_bayes.py`, `test_evaluation.py` | Classifier maths by hand; metrics |
| `test_suggest_api.py`, `test_evaluate_command.py` | Suggest endpoint; production α = the protocol's choice |
| `test_forecast.py`, `test_anomalies.py`, `test_monthly.py` | Holt, robust z-score, monthly series |
| `test_dashboard_api.py`, `test_evaluate_analytics.py` | Forecast and anomaly endpoints; settings = dev choices |
| `test_recurring.py`, `test_recurring_api.py`, `test_evaluate_recurring.py` | Recurring detection, endpoint, settings = dev choice |
| `test_api_docs.py` | OpenAPI schema complete, warning-free, and matching real responses |

### Frontend

| | File | Why |
|---|---|---|
| M | `frontend/package.json`, `package-lock.json` | vitest and a `test` script |
| M | `frontend/vite.config.ts` | `/api` dev proxy; test settings (fixed time zone) |
| M | `frontend/Dockerfile` | Node 22 (Vite 7 needs ≥ 20.19), `npm ci` |
| M | `frontend/src/api/api.ts` | Token refresh fixed: at most once, never for auth endpoints, network errors passed through |
| A | `frontend/src/api/api.test.ts` | Tests for the refresh logic |
| A | `frontend/src/api/errors.ts`, `errors.test.ts` | Turns DRF validation errors into readable messages |
| M | `frontend/src/pages/Register.tsx` | Shows the server's validation messages |
| M | `frontend/src/pages/Login.tsx` | Lint fix |
| M | `frontend/src/components/TransactionForm.tsx` | Category suggestions as you type (debounced, cancellable), local-date default |
| A | `frontend/src/suggestions.ts`, `suggestions.test.ts` | When to ask, when to auto-select (≥ 60%), formatting |
| A | `frontend/src/dates.ts`, `dates.test.ts` | Today's date in local time (the old default was UTC) |
| M | `frontend/src/pages/Dashboard.tsx` | Forecast and anomaly panels, shared nav, totals via `summarize()`, lint-clean fetching |
| A | `frontend/src/summary.ts`, `summary.test.ts` | Dashboard totals added in cents |
| A | `frontend/src/analytics.ts` | Response types for the analytics endpoints |
| A | `frontend/src/charts.ts`, `charts.test.ts` | Clean axis ticks, money and month formatting |
| A | `frontend/src/components/ForecastChart.tsx` | Hand-written SVG chart (no chart library) |
| A | `frontend/src/components/ForecastPanel.tsx` | Forecast card: headline, chart, backtest, per-category table |
| A | `frontend/src/components/AnomalyList.tsx` | Unusual transactions list |
| A | `frontend/src/components/NavBar.tsx` | Shared navigation |
| A | `frontend/src/pages/Subscriptions.tsx` | Subscriptions page |
| A | `frontend/src/subscriptions.ts`, `subscriptions.test.ts` | Days until, coming up, charges in a window |
| M | `frontend/src/App.tsx` | `/subscriptions` route |

### Docs (all new)

`docs/task0-fixes.md`, `docs/seed-and-tests.md`, `docs/category-classifier.md`,
`docs/forecast-and-anomalies.md`, `docs/recurring-payments.md`, `docs/ci-and-api-docs.md`,
`docs/architecture.md`, and this file.

Unchanged on purpose: `LICENSE` and all upstream notices.

---

## (b) Ten interview questions, with short answers from this code

**1. You found an IDOR. What was it and how did you fix it?**
DRF's `PrimaryKeyRelatedField` looked a category id up in `Category.objects.all()`, so
Bob could create a transaction with Alice's category id and then read its name back
through `category_name`. I reproduced it with a script, wrote a failing test, then
`OwnCategoryField`
(`transactions/serializers.py`), which scopes the lookup to `request.user`. A foreign id
now fails exactly like a non-existent one ("Invalid pk"), so the error doesn't even
confirm the id exists. The same idea fixed the `?category=` filter
(`ModelChoiceFilter(queryset=own_categories)` in `filters.py`) and is why every viewset
filters in `get_queryset()`: another user's object is a 404, not a 403.

**2. Why write Naive Bayes yourself, and how does it make a prediction?**
So I can explain every line, which was a requirement. Score per category: log P(c) plus,
for each known word, count × log P(w|c), where
P(w|c) = (count(w, c) + α) / (tokens in c + α|V|) (Laplace smoothing), plus
log P(type|c) for income vs expense. I work in log space because multiplying many small
probabilities underflows to 0. Probabilities come from a softmax that subtracts the
maximum score first (log-sum-exp), so `exp` never underflows. Unknown words are skipped,
because they carry no evidence.

**3. How did you choose the smoothing α, and why not the textbook α = 1?**
Ten dev seeds, with a chronological split inside each (train on older, test on newer). I
took the largest α within one standard error of the best (one-standard-error rule), which
gave 0.25. Then I reported once on ten separate test seeds: 95.3% ± 2.7% accuracy,
97.1% top-3, against 24.5% for "most common category". α = 1 scored 92.2%. It adds |V|·α
= 100 imaginary tokens to a category like Rent that has only 16 real ones, which
flattens small categories.

**4. The model is trained on every request. Isn't that slow? Why not save it?**
For one user it's a few hundred short descriptions: counting words takes milliseconds,
and it means a correction is learned on the very next request, with no cache to
invalidate. The model is additive (`add`/`remove` exist and are tested), so at scale I'd
keep per-user counts in a cache and update them on write, instead of retraining.

**5. Explain Holt's method and how you know the forecast is any good.**
Two numbers updated each month: level = α·y + (1−α)(level + trend), and
trend = β(level change) + (1−β)·trend. The forecast is level + trend, clipped at 0. Start
values: level = first month, trend = 0. I only use completed months (the current month
is shown as "spent so far"), and I drop the first, partial month. To judge it I use a
rolling-origin backtest: each month is forecast from earlier months only, scored with MAE.
On test seeds with 18 months of data it misses by $63 vs $92 for "same as last month", and
it is the best method on app-sized 6-month data. Honest caveat: with 18 months of this
trend-free synthetic data the long-run mean is slightly better ($61).

**6. Per-series fitting of α and β sounds better than fixed values. Why didn't you use it?**
Because the evaluation said no. Grid-searching α and β on 4–15 points per category fits
the noise. It often picks α = 1 ("next month = this month"), and its MAE was worse ($73
vs $63) with a much larger spread. A fixed α = 0.1, β = 0.05 chosen on dev seeds
generalised better. A test fails if the production setting stops matching the dev
choice.

**7. Why a robust z-score for anomalies, and what happens when MAD is 0?**
A normal z-score uses the mean and the standard deviation, and one huge purchase
inflates both, hiding itself. With n values the classic z can never exceed (n−1)/√n,
which is 2.47 for n = 8. The modified z = 0.6745·(x − median)/MAD uses statistics that
ignore a few outliers. I score per category and on log(amount), so "4× usual" counts the
same for coffee and rent. When more than half the values are identical (a fixed $22
class), MAD = 0, so I fall back to the mean absolute deviation (× 1.2533). Categories
with fewer than 8 expenses are skipped and reported, not guessed.

**8. Your anomaly detector has precision 0.35. Is that a failure?**
It's an honest number with a known cause. Ground truth is only the 3 outliers I planted,
and most false positives come from categories that mix bills of different sizes (the
electric bill always looks expensive next to the internet bill in Utilities). I chose the
threshold by F1 on dev seeds (5.0 instead of the textbook 3.5, which flagged far more),
giving recall 0.77 on test seeds. The fix is a per-merchant baseline, which the
recurring-payment grouping makes possible.

**9. How does recurring-payment detection work, and what did the evaluation change?**
Group by merchant (first two words of the tokenized description, so store ids and cities
drop off), take the gaps between distinct dates, and call it recurring if the median gap
is in a weekly/biweekly/monthly/yearly window and at least 70% of gaps are on schedule.
A double gap counts as one missed payment. The evaluation (with my own added noise:
missed payments, ±2-day shifts, city suffixes) found a grouping bug: payroll lines that
*all* had different cities never merged. It also showed that a standard-deviation rule
loses 40% of real series when a payment is missed. Result on noisy test data: precision
and recall 0.93, against 0.27 precision without the gap test.

**10. What does your CI actually prove?**
Three jobs. (1) The backend test suite on **PostgreSQL** with `DEBUG=false` (locally I
use SQLite), plus `makemigrations --check` and an OpenAPI schema that must generate with
zero warnings. (2) Frontend lint, vitest and a type-checked build. (3) `docker compose up`
with random secrets, then a smoke test through nginx: SPA routes, static files, 401
without a token, seed and login, every feature endpoint. Docker isn't installed on my
laptop, so the first CI run was the first time the Docker setup was ever verified, and
the first time the tests ran on PostgreSQL. Both passed.

*Likely follow-up: "How much of this did AI write?"* Answer honestly. I used Claude Code
as a pair programmer and the README says so. I set the requirements (tests first,
algorithms from scratch, dev/test protocol), reviewed each change, and I can explain
and modify every line; the docs are the evidence.

---

## (c) Resume bullet

> Extended an open-source Django REST Framework + React finance tracker (fork of
> KESHABWI/Clarity): fixed 4 security bugs (cross-user data access via foreign IDs, an id-existence leak, a secret key leaked in git
> history, unvalidated passwords), implemented from scratch a per-user Naive Bayes
> categorizer (95% held-out accuracy vs 25% baseline), Holt spending forecasts, robust
> z-score anomaly detection and recurring-payment detection, each evaluated on a dev/test
> protocol, and added 214 pytest tests with GitHub Actions CI on PostgreSQL and Docker.

Every number is in the docs and reproducible (`evaluate_*` commands, `pytest`). Accuracy
is on synthetic data. If asked, say so: that's what the docs say.

---

## Merging into `main` on my fork

`main` on my fork is still exactly the upstream commit the branch started from
(`9eef9ce`), so the merge has no conflicts. **Never target `KESHABWI/Clarity`.**

**Option A: a pull request inside my fork (recommended; CI runs on it).**
1. Open https://github.com/Shagun-2803/Clarity/compare/main...feature/portfolio-extensions
2. Check the bar at the top: **base repository must be `Shagun-2803/Clarity`**, base
   `main`. On a fork, GitHub often pre-selects the upstream repository. If it shows
   `KESHABWI/Clarity`, change it before creating the PR.
3. Create the pull request, wait for the three CI checks to pass, then merge it (a merge
   commit keeps the 49 small commits visible).

**Option B: from the command line.**

```powershell
git switch main
git pull origin main
git merge --no-ff feature/portfolio-extensions -m "Merge feature/portfolio-extensions"
git push origin main
```

Then check that `git remote -v` lists only `origin` (my fork). There is no `upstream`
remote in this clone, so nothing can be pushed to KESHABWI/Clarity by accident.
Afterwards, CI runs on `main` too (the workflow triggers on pushes to `main`).
