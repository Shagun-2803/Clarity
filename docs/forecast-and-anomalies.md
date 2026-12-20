# Task 3: Spending forecast and unusual transactions

Two new dashboard endpoints, both written from scratch in plain Python (no numpy
needed, no statsmodels, no external service):

| Endpoint | What it answers |
|---|---|
| `GET /api/dashboard/forecast/` | "How much will I probably spend this month, per category?" |
| `GET /api/dashboard/anomalies/` | "Which of my expenses are unusual for their category?" |

Both need a JWT, both only ever read the requesting user's rows, and both are computed
on each request from the current data (so an edit or a new transaction shows up
immediately; with a few hundred rows per user this takes milliseconds).

## Where the code is

| File | Role |
|---|---|
| `backend/transactions/analytics/forecast.py` | Holt's method, grid search, rolling backtest, MAE (pure) |
| `backend/transactions/analytics/anomalies.py` | median, MAD, robust z-score, per-group detection (pure) |
| `backend/transactions/analytics/monthly.py` | turns transactions into complete-month series (pure) |
| `backend/transactions/dashboard.py` | loads the user's expenses, calls the pure code, shapes the JSON; holds the chosen settings |
| `backend/transactions/views.py`, `urls.py` | `ForecastView`, `AnomaliesView` |
| `backend/transactions/management/commands/evaluate_analytics.py` | the evaluation below |
| `frontend/src/components/ForecastPanel.tsx`, `ForecastChart.tsx`, `AnomalyList.tsx` | dashboard UI |
| `frontend/src/charts.ts` | axis ticks and number formatting (pure, unit-tested) |

"Pure" means no database and no Django: the unit tests feed them plain lists, so the
maths is tested separately from the plumbing.

---

## Part 1: forecasting next month's spending

### Step 1: turn transactions into monthly series

For each expense category, add up the amounts per calendar month
(`monthly.py`). Three decisions:

1. **Only complete months go into the model.** The current month (December on
   2026-12-21) is unfinished. Using it would make the newest month look small and teach
   the model a fake downward trend. It is reported separately as "spent so far".
2. **The first month with data is dropped too.** A user who signed up on 21 June has
   only ten days of June. Treating that as a full month would make June look like a cheap
   month.
3. **Missing months are 0, not "unknown".** If you bought nothing in the Shopping
   category in November, you spent $0 there, and the forecast should know that.

So the forecast is for the **current calendar month**, made only from months that are
over. The dashboard shows it next to what you have spent so far this month.

### Step 2: Holt's linear exponential smoothing

Holt's method keeps two numbers per series and updates them once per month:

```
level_t = alpha * y_t + (1 - alpha) * (level_{t-1} + trend_{t-1})
trend_t = beta  * (level_t - level_{t-1}) + (1 - beta) * trend_{t-1}
forecast for next month = level + trend
```

- **level** is "what a typical month looks like now". Each new month pulls it
  towards that month's actual value. **alpha** (0 to 1) is how hard: alpha = 1 means
  "next month = this month", and a small alpha means "average over many months".
- **trend** is "how much the level is changing per month". **beta** controls how fast
  the trend reacts.
- Start values: `level_0 = first month`, `trend_0 = 0`. With only 5 noisy months,
  starting the trend at `y_1 - y_0` would turn one random jump into a trend that takes
  months to wear off. Starting at 0 means "no trend until the data shows one".
- A forecast below 0 is clipped to 0 (you can't spend negative money).

**Worked example (it is also a unit test):** series 10, 12, 14 with alpha = beta = 0.5.

| month | y | prediction before seeing y | level after | trend after |
|---|---|---|---|---|
| 0 | 10 | (start) | 10 | 0 |
| 1 | 12 | 10 + 0 = 10 | 0.5·12 + 0.5·10 = 11 | 0.5·(11−10) + 0.5·0 = 0.5 |
| 2 | 14 | 11 + 0.5 = 11.5 | 0.5·14 + 0.5·11.5 = 12.75 | 0.5·(12.75−11) + 0.5·0.5 = 1.125 |

Forecast for month 3 = 12.75 + 1.125 = **13.875**. It trails the true 16 because the
trend starts at 0 and has to "learn" that the series is rising.

Why Holt and not plain least-squares regression? A regression line weights a month from
a year ago as much as last month. Exponential smoothing weights recent months more, which
is what you want for spending habits that drift. It also takes only a few lines of
arithmetic per month, so every line can be explained.

**Little data:** 0 complete months means no forecast (`insufficient_data`). 1 month
means "same again" (`last_value`). From 2 months on, Holt is used (`holt`).

### Step 3: choosing alpha and beta

`fit_holt` can pick alpha and beta per category by grid search: try alpha in 0.1…1.0 and
beta in {0.05, 0.1, 0.2, 0.3, 0.5}, and keep the pair with the smallest sum of squared
one-step-ahead errors. That sounds better than one fixed pair, but **the evaluation below
shows it is worse**: with 4–15 points per category the search fits the noise. It happily
picks alpha = 1 ("next month = this month") because that happened to fit a few points
well. So production uses one **fixed pair, alpha = 0.1, beta = 0.05**, chosen on dev
data (`FORECAST_ALPHA`/`FORECAST_BETA` in `dashboard.py`).

### Step 4: backtest ("would this have worked in the past?")

A **rolling-origin backtest**: for every month t from the 4th on, forecast month t using
**only months before t**, then compare with what really happened. Score = **MAE** (mean
absolute error): the average size of a miss, in dollars. It is reported against the
simplest sensible baseline, **"same as last month"**.

The API returns this per category and pooled. The dashboard shows the pooled number, for
example on the demo user: *average miss $196.82 vs $293.37 for "same as last month"* (18
category-months). That is the user's own history, so it is honest but small.

### Response

```json
{
  "month": "2026-12",
  "history_months": ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"],
  "categories": [
    {"category": 3, "category_name": "Rent", "history": [1850.0, 1850.0, 1850.0, 1850.0, 1850.0],
     "forecast": 1850.0, "method": "holt", "alpha": 0.1, "beta": 0.05, "spent_so_far": 1850.0,
     "backtest": {"points": 2, "mae_holt": 0.0, "mae_last_month": 0.0}}
  ],
  "total": {"history": [3388.47, 3628.84, 3107.66, 5291.3, 3087.79], "forecast": 3540.07, "spent_so_far": 3480.2},
  "backtest": {"points": 18, "mae_holt": 196.82, "mae_last_month": 293.37}
}
```

Only expenses are used. Expenses with no category are grouped as "Uncategorised". The
total forecast is the sum of the category forecasts.

---

## Part 2: unusual transactions (robust z-score)

### Why not the normal z-score?

The usual z-score is `(x − mean) / standard deviation`. It breaks on exactly what we want
to find: one huge purchase pulls the mean up and inflates the standard deviation, which
**shrinks its own z-score**.

Example: a category with 10, 11, 12, 13, 14, 15, 16 and **100**.
- Classic: mean 23.9, sample std 30.8, so z(100) = **2.47**. That is below a typical cut-off
  of 3, so it is not flagged. In fact, with n values the classic z can never exceed
  (n−1)/√n, which is 2.47 for n = 8, so on a small category it can *never* fire.
- Robust: median 13.5. The distances from the median are 3.5, 2.5, 1.5, 0.5, 0.5, 1.5, 2.5,
  86.5, whose median (the **MAD**) is 2. So z(100) = 0.6745 × 86.5 / 2 = **29.2**. Flagged.

### The formula (Iglewicz & Hoaglin, 1993)

```
MAD = median(|x_i − median(x)|)
z_i = 0.6745 · (x_i − median) / MAD
```

The median and the MAD ignore a few extreme values, unlike the mean and the std.
0.6745 is the 75th percentile of the standard normal distribution: for normal data,
MAD / 0.6745 ≈ standard deviation, so z is on the familiar "standard deviations" scale.

### Decisions and edge cases

- **Per category.** $400 is huge for Dining and normal for Rent, so each category is
  scored against itself.
- **On log(amount)** (`ANOMALY_LOG_SCALE = True`). Spending is right-skewed: many small
  amounts and a few big ones. On a log scale "4× the usual" counts the same for coffee
  and for rent, and the distribution becomes roughly symmetric, which the z-score
  assumes. The evaluation below checks this choice.
- **Too little data:** a category with fewer than **8** expenses is skipped and
  *reported as skipped* ("Not checked: Rent (6)"), instead of guessing.
- **MAD = 0:** when more than half the values are identical (a weekly $22 yoga class
  dominates Health & Fitness), MAD is 0 and the formula would divide by zero. Then we
  fall back to the mean absolute deviation around the median:
  `z = (x − median) / (1.253314 · MeanAD)`. (1.253314 = √(π/2) plays the same role as
  0.6745 above.) This is how the demo's $88.20 CVS Pharmacy purchase is caught. The API
  returns `"method": "meanad"` for it.
- **All values identical:** nothing is unusual, every z = 0 (`"constant"`).
- The UI shows the amount relative to the category median ("▲ 23× typical ($17.91)")
  instead of a raw z, because that is what a user can understand. The z is in the tooltip
  and the API.

---

## Evaluation (`python manage.py evaluate_analytics`)

The same protocol as the classifier (docs/category-classifier.md): every setting is
chosen on **dev seeds 1–10** of the demo-data generator, and the final numbers are
reported on **test seeds 11–20**, which were never used for a decision. A test
(`tests/test_evaluate_analytics.py`) fails if the settings in `dashboard.py` stop matching
what the dev protocol selects.

**The data is synthetic.** The generator draws each merchant's amounts from fixed
distributions and has no seasonality or real trends. These numbers show the method works
as designed. They do not prove how it does on a real person's bank history.

### Forecast

Each seed is generated with 18 months of data (about 16 complete months). Score = MAE over
all (category, month) backtest points.

**Dev seeds 1–10:**

| Method | MAE ($) |
|---|---|
| Holt, alpha/beta fitted per series | 75.26 ± 8.95 |
| **Holt, fixed alpha=0.1, beta=0.05** (best Holt variant on dev) | **65.28 ± 4.34** |
| Holt, fixed alpha=0.3, beta=0.1 | 71.20 ± 3.72 |
| Holt, fixed alpha=0.5, beta=0.2 | 80.49 ± 4.62 |
| Baseline: same as last month | 92.87 ± 5.60 |
| Baseline: mean of last 3 months | 72.30 ± 4.13 |
| Baseline: mean of all past months | 63.85 ± 4.04 |

(12 fixed pairs were tried; the full table is printed by the command.)

**Test seeds 11–20:**

| Method | 18 months of data | 6 months, as in the app |
|---|---|---|
| Holt, fitted per series | 72.70 ± 10.29 | 230.98 ± 63.66 |
| **Holt, alpha=0.1, beta=0.05 (production)** | **63.01 ± 4.06** | **175.63 ± 11.86** |
| Same as last month | 91.52 ± 6.64 | 286.65 ± 16.33 |
| Mean of last 3 months | 69.37 ± 4.63 | 203.25 ± 13.76 |
| Mean of all past months | 61.12 ± 4.16 | 192.87 ± 14.41 |

What this says, honestly:
- Holt (production setting) misses by about **31% less than "same as last month"** (63 vs
  92 dollars), and is the best method on the app-sized 6-month data.
- With 18 months of this **trend-free** synthetic data, the plain long-run average is
  slightly better (61 vs 63, well within one standard deviation). That is expected: when
  nothing changes over time, the best forecast is the long-run average, and a small alpha
  makes Holt close to that average anyway. Holt's advantage is that it can follow a real
  trend (a rent increase, a new habit), which this data does not contain.
- Fitting alpha/beta per series is worse than one fixed pair and has a much larger spread:
  it overfits.
- The 6-month MAEs are much larger because each one is computed from only 2 forecast
  months per category, and one big purchase (the planted $2,199 laptop) dominates that.

### Anomalies

Ground truth = the 3 outliers the generator plants in each dataset (a $412 dinner, a
$2,199 laptop, a $285 tow truck). Every other flag counts as a **false positive**, even if a
human might also find it unusual.

**Dev seeds 1–10 (30 planted anomalies):**

| Scale | Threshold | TP | FP | FN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| log | 3.0 | 30 | 82 | 0 | 0.27 | 1.00 | 0.42 |
| log | 3.5 | 30 | 72 | 0 | 0.29 | 1.00 | 0.45 |
| log | 4.0 | 30 | 59 | 0 | 0.34 | 1.00 | 0.50 |
| **log** | **5.0** | 26 | 40 | 4 | 0.39 | 0.87 | **0.54** |
| raw | 3.0 | 30 | 129 | 0 | 0.19 | 1.00 | 0.32 |
| raw | 3.5 | 30 | 103 | 0 | 0.23 | 1.00 | 0.37 |
| raw | 4.0 | 30 | 81 | 0 | 0.27 | 1.00 | 0.43 |
| raw | 5.0 | 30 | 54 | 0 | 0.36 | 1.00 | 0.53 |

Chosen on dev (best F1): **log scale, threshold 5.0** (`ANOMALY_THRESHOLD` in
`dashboard.py`). The textbook 3.5 flags too much on this data. The log scale gives fewer
false positives than raw at every threshold.

**Test seeds 11–20 with that setting:** TP 23, FP 43, FN 7, so **precision 0.35, recall
0.77**. About 1 in 3 flags is a planted outlier, and 3 of 4 planted outliers are found. Per
user that is about 6–7 flags in 6 months.

Where the false positives come from (test seeds 11–20, counted in a first run with the textbook threshold 3.5):
Utilities / PG&E electric bill (31), Health & Fitness / CVS, dental copay, Walgreens (22).
In both cases **one category mixes several regular bills of different sizes**: the
electric bill is always about 2× the internet bill, so next to the Utilities median it
looks "unusual" every month. On the demo user you can see this: the $115.97 PG&E bill is
flagged as "1.8× typical".

**Trade-off:** recall 0.77 vs 1.00 at a lower threshold. I chose F1 because a list that is
mostly false alarms gets ignored. The threshold is one constant, so a product could expose
it as a "sensitivity" setting.

---

## The dashboard

- **Forecast panel:** the forecast total as the headline, with spent so far and its
  percentage. Below it, a hand-written SVG column chart with no chart library: completed
  months as columns, the current month hatched as "so far", and the forecast as a dashed
  reference line labelled with its value. Hovering or focusing a column shows its value.
  Under the chart: the backtest sentence, a per-category table (last month, forecast, so
  far, a progress bar, and "▲ over" when a category already exceeds its forecast), and
  a collapsible table of the monthly totals (the same numbers as the chart, for screen
  readers and copying).
- **Unusual transactions:** newest first, 5 shown with "Show all". Each shows the amount,
  date, category, and "N× typical (median)". A footnote names the method, the threshold
  and the skipped categories.
- Both panels reload whenever the transaction list is refetched (after an add or an edit).

## Tests

- `tests/test_forecast.py` (14 cases): Holt by hand, start values, parameter validation,
  non-negative forecasts, grid-search determinism, little-data fallbacks, backtest uses
  only past data, MAE.
- `tests/test_anomalies.py` (9): median/MAD, a hand-computed z, one huge value does not hide
  itself, the MAD = 0 fallback, constant groups, minimum count, log vs raw, direction.
- `tests/test_monthly.py` (5): month arithmetic across years; first and current month
  excluded with zero filling; no rows; data only in the current month; future-dated rows ignored.
- `tests/test_dashboard_api.py` (11): auth required, month window, Rent = 1850 forecast,
  income excluded, totals add up, backtest present, per-user isolation for both endpoints,
  empty user, the 3 planted anomalies flagged, small categories skipped and reported.
- `tests/test_evaluate_analytics.py` (1): production settings = dev choices.
- `frontend/src/charts.test.ts` (7): clean axis maximum and ticks, money/month formatting.

## Limitations

- The data is synthetic (see above).
- Categories mix merchants. A per-merchant baseline (using the recurring-payment
  grouping from Task 4) would remove most false positives.
- Forecasts are per category and ignore known future events (an annual bill due this
  month). An annual subscription detected in Task 4 could be added on top.
- The "current month" is decided in the server's time zone (`TIME_ZONE = 'UTC'`), not the
  user's, so for a few hours around midnight on the 1st it can be the wrong month.
- No caching: it is recomputed on every dashboard load. That is fine at this scale; at
  scale it would be cached per user and invalidated on writes.
