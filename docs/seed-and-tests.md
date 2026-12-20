# Task 1: Demo data (`seed_demo`) and the API test suite

## Running it

```powershell
cd backend
.\venv\Scripts\python manage.py seed_demo            # user "demo", password "demo-pass-2026"
.\venv\Scripts\python -m pytest                      # 91 tests, ~40 s on SQLite
```

Options: `--username`, `--password` (or the `DEMO_PASSWORD` environment variable),
`--months` (default 6), `--seed` (default 42), `--end-date YYYY-MM-DD` (default today).

> The demo password is public. `seed_demo` is for local and demo databases only.

---

## Part 1: The demo data

### Design: a pure generator plus a thin command

The work is split into two files:

| File | Job | Touches the database? |
|---|---|---|
| `transactions/demo_data.py` | `generate(end, months, seed)` returns a list of `DemoTransaction` dataclasses | No |
| `transactions/management/commands/seed_demo.py` | Creates the user and categories, then saves the list | Yes |

**Why split it?** The interesting logic (what realistic data looks like) can be
unit-tested in milliseconds with no database. The command stays small enough
to read in one go. Tasks 2–4 can also call `generate()` directly to evaluate
the classifier, the forecasts and the subscription detection on known data.

### Reproducibility

All randomness comes from a single `random.Random(seed)` object, and the
generator always does things in the same order: monthly bills, then the weekly
class, then everyday spending (day by day, with categories in a fixed order),
then freelance income, then anomalies. So the same `(end, months, seed)` always
gives exactly the same list. The tests check this. I need it so the accuracy
numbers in later tasks can be reproduced.

### What the data contains (6 months, seed 42: 263 transactions)

| Kind | Examples | Why it is there |
|---|---|---|
| Monthly, fixed amount | Rent 1850.00 on the 1st, Netflix 15.49 on the 7th, Spotify, gym, internet | Subscription detection (Task 4): ~30-day gaps, zero amount variance |
| Monthly, varying amount | Phone bill (±2.50), electricity (seasonal ±35, peaks in January) | Recurring but not identical; gives the forecast a trend |
| Monthly income | Payroll on the 25th; a weekend payday moves to Friday | Realistic gaps of 28–33 days, not exactly 30 |
| Weekly | Yoga class every Tuesday, 22.00 | The 7-day case for subscription detection |
| Everyday spending | Groceries, dining, transport, shopping, entertainment, pharmacy | Classifier training data (Task 2) |
| Irregular income | Freelance payouts every 35–70 days | Income that is *not* a subscription (a negative case) |
| Outliers | 412.00 dinner, 2199.00 laptop, 285.00 tow truck | Known anomalies for Task 3 to find |

**Everyday spending model.** On each day, each category happens with a fixed
probability `p` (for example dining 0.35, groceries 0.28). This is a
*Bernoulli process*: the number of dining transactions in a month is roughly
binomial, with mean 30 × 0.35 ≈ 10.5.

**Amounts are log-normal.** Real spending is right-skewed: lots of small
coffees and a few big shops. Amounts can never be negative. If
`X ~ Normal(μ, σ)` then `e^X` is log-normal with mean `e^(μ + σ²/2)`. I want the
mean to equal a "typical" amount `m`, so I solve for μ:

```
μ = ln(m) − σ²/2          (σ = 0.45)
```

Amounts are rounded to cents with `ROUND_HALF_UP` on a `Decimal`, never a
float, and floored at 1.00.

**Bank-style descriptions.** 40% get a store number (`#4821`) and 30% get a
city (`OAKLAND CA`). Some merchants are deliberately ambiguous across
categories: `UBER TRIP` is Transport but `Uber Eats order` is Dining, and
`AMAZON.COM order` is Shopping but `Amazon Fresh order` is Groceries. A good
classifier has to use the *other* words, not just the brand.

### The command

- Runs inside `transaction.atomic()`, so a failure never leaves a half-seeded
  user.
- **Resets only that user**: it deletes their transactions, then their
  categories, then recreates everything. Running it twice gives the same state.
  Other users are never touched (tested).
- **Refuses staff and superuser accounts**, so `--username admin` can't wipe an
  admin's data by accident.
- Uses `bulk_create` (one INSERT instead of 263). Note that `bulk_create`
  skips model validators such as "amount > 0". That's acceptable here because
  the generator's own tests guarantee positive amounts in whole cents.

---

## Part 2: The tests

The suite is pytest-django, using fixtures from `tests/conftest.py` (`alice`, `bob`,
`client_for(user)`, …). Each test runs in a transaction that is rolled back
afterwards, so tests don't affect each other.

| File | What it proves |
|---|---|
| `test_auth.py` | Register (password hashed, never returned; duplicate or invalid input → 400; **weak passwords rejected**), login gives an access + refresh pair, wrong password → 401, refresh works, an access token can't be used as a refresh token, every API endpoint needs a token, garbage tokens → 401 |
| `test_crud.py` | Create/read/update (PUT and PATCH)/delete for transactions and categories; the owner comes from the token and is never taken from the body; field validation; newest-first ordering; filtering by type and category; `?ordering=amount`; deleting a category keeps its transactions (`SET_NULL`) |
| `test_isolation.py` | For **every** HTTP method, another user's object is indistinguishable from a missing one (same 404 and same body), and it's left unchanged. Lists show only your own rows. Also checked end to end with a real JWT |
| `test_transaction_security.py` | (Task 0) You can't attach another user's category |
| `test_demo_data.py` | Generator: deterministic, date range, volume, cents, category/type consistency, one rent and one salary per month, exact 7-day weekly gaps, fixed subscription prices, anomalies present |
| `test_seed_demo.py` | The command writes exactly `generate()`'s output, the demo user can log in through the API, it's idempotent, other users are untouched, staff accounts are refused, a bad date is rejected |

`force_authenticate` skips JWT parsing to keep most tests fast and focused. The
auth tests and one isolation test use real tokens, so the JWT path is still
covered end to end.

### Bugs the new tests found (each fixed in its own commit, test first)

1. **Weak passwords were accepted.** Django's `create_user()` doesn't run
   `AUTH_PASSWORD_VALIDATORS`. Only Django's own forms do. The API accepted `"1"`.
   `UserSerializer.validate()` now calls `validate_password()` with an unsaved
   `User`, so the "too similar to the username" check works too. The register
   page now shows the server's reasons instead of always saying the username
   might be taken.
2. **The category filter revealed which ids exist.** `?category=<another user's id>`
   returned `200 []`, while an id that doesn't exist returned `400`. Comparing
   the two lets someone enumerate ids. A `FilterSet` whose `queryset` is a
   function of the request now limits the choices to your own categories, so
   both cases return 400. It's the same principle as the Task 0 serializer
   fix: **someone else's object must look exactly like a missing one.**
3. **`category_name` disappeared** from the JSON when a transaction had no
   category, because `ReadOnlyField` raises `SkipField` on `None`. It's now
   always present (`null` when there is no category), so the response shape
   doesn't depend on the data.

### What's not covered yet

- The test suite runs on SQLite locally. PostgreSQL is covered once CI exists
  (Task 5).
- The transaction list has no pagination. The demo user's 263 rows load in
  one request, which is fine at this size.
