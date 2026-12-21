# Task 4: Recurring payments and the Subscriptions page

`GET /api/transactions/recurring/` finds subscriptions, bills and regular income in
a user's own transactions and says when each is next expected. The new
**Subscriptions** page shows them. No external service and no machine-learning
library are used: just grouping, sorting and a median.

## Where the code is

| File | Role |
|---|---|
| `backend/transactions/analytics/recurring.py` | grouping, gap test, next date, status (pure) |
| `backend/transactions/dashboard.py` | `recurring_for_user`: loads the user's rows, picks the category, shapes JSON; holds the chosen settings |
| `backend/transactions/views.py` | `recurring` action on `TransactionViewSet` |
| `backend/transactions/management/commands/evaluate_recurring.py` | the evaluation below |
| `frontend/src/subscriptions.ts` | date helpers (pure, unit-tested) |
| `frontend/src/pages/Subscriptions.tsx`, `components/NavBar.tsx` | the page and the shared nav bar |

## How it works

### Step 1: group transactions by merchant

Bank descriptions for the same merchant are rarely identical:

```
NETFLIX.COM
NETFLIX.COM #4411
ACME CORP PAYROLL OAKLAND CA
ACME CORP PAYROLL SAN FRANCISCO CA
```

1. **Words only.** Lower-case the description and keep words of 2+ letters (the same
   tokenizer as the category classifier). Numbers disappear, so store ids and reference
   numbers like `#4411` do not split a merchant.
2. **First two words.** Banks put the merchant name first and append locations after it,
   so the key is the first two words: "acme corp", "netflix com", "uber trip".
3. **Fold one-word merchants.** A key that starts with a shorter key is merged into it
   ("ikea san" starts with "ikea"). Without this, "IKEA" and "IKEA SAN FRANCISCO CA"
   would be two merchants.
4. **Income and expenses stay separate**, so a refund or transfer with the same name
   never mixes with the payment.

The first version used *all* the words and only folded suffixes into an existing shorter
description. The evaluation found the flaw: when **every** payroll line has a city, and
the cities differ, there is no bare description to fold into, so the payroll was split
into several groups and never detected. Keeping two words fixed it, and a test now
covers that case. The cost is that two different merchants with the same first two words
("Transfer to Ann", "Transfer to Bob") merge. Their combined dates are irregular, so
the usual result is a missed series rather than a false one.

### Step 2: are the dates regular?

For each group, take the **distinct dates** (two charges on one day count once), sort
them, and compute the gaps in days. Then:

| Period | Gap window (days) | "Missed one" window |
|---|---|---|
| weekly | 6–8 | 12–16 |
| every 2 weeks | 12–16 | 24–32 |
| monthly | 25–35 | 50–70 |
| yearly | 350–380 | 700–760 |

A group is recurring when:

1. it has **at least 3 payments** (2 payments are one gap, and one gap proves nothing), and
2. its **median gap** falls in one period's window ("near 7, 14, 30 or 365 days"), and
3. at least **70% of gaps are on schedule** ("low variance"). A gap of about two periods
   also counts: a missed or skipped payment should not hide a subscription.

The median instead of the mean makes the check robust to one odd gap. The **share on
schedule** is the "low variance" test. Gaps of 20, 41, 30, 25 and 37 days have a median of
exactly 30, but only 2 of 5 are in the 25–35 window, so the group is rejected.

Why not the usual variance or standard deviation? One missed month turns gaps of
`31, 30, 31, 31` into `31, 61, 31`, and the standard deviation jumps. The evaluation
below compares both: the standard-deviation rule loses a third of the real series on
noisy data.

The monthly window is wide (25–35) because months are 28–31 days long and payroll moves
to the Friday before a weekend. The windows were fixed by reasoning, not tuned. Only the
70% share and the minimum of 3 payments were chosen on data (below).

### Step 3: what the API returns for each series

| Field | How |
|---|---|
| `name` | the most common original description in the group (ties: the shortest) |
| `period` | weekly / biweekly / monthly / yearly |
| `amount` | **median of the last 3 payments**, so a price rise shows up after 2 payments, and one odd charge does not |
| `monthly_cost` | `amount × 30.44 / period length in days` (weekly $22 is $95.66 a month) |
| `next_expected` | last date + 7 or 14 days, or + 1 or 12 months **on the usual day of the month** (a bill usually charged on the 31st is expected on 28 Feb, then on 31 Mar again) |
| `status` | `overdue` when today is past `next_expected` plus the window's slack (about 4.5 days for monthly), otherwise `active` |
| `category` | the category used most often on its transactions |
| `transactions` | id, date and amount of each payment, for checking |

Plus `monthly_total` for recurring expenses and for recurring income.

## The Subscriptions page

- Three numbers: recurring expenses per month, recurring income per month, and the
  expected charges in the next 30 days. That last one counts a weekly class each week it
  is due (an earlier version counted it once, which I caught while checking the page:
  13 charges, not 9).
- A table for subscriptions and bills and one for regular income: name, category,
  how many payments since when (hover for every date and amount), how often, amount,
  monthly cost, next expected date in words ("in 11 days"). Late series say "Late:
  expected 14 days ago. Cancelled?"
- "Coming up": active series due in the next 30 days, soonest first.
- The nav bar (shared with the Dashboard) links the two pages.

## Evaluation (`python manage.py evaluate_recurring`)

**Ground truth:** the demo generator plants 9 recurring series per dataset: 8 monthly
(rent, payroll, gym, Netflix, Spotify, internet, phone, electricity) and a weekly yoga
class. Every other detected series is a false positive. The hard negatives are everyday
merchants: Starbucks or Trader Joe's appear often, but on random days. A detection only
counts if the **period** is also right.

**Clean vs noisy.** The generator's recurring payments are perfectly regular, so I added
noise of my own: about 8% of payments missed, dates moved by up to ±2 days (±1 for the
weekly class), and bank-style suffixes ("#1234 OAKLAND CA") added. This noise is also
synthetic; it makes the test harder, not real.

Settings are chosen on **dev seeds 1–10** (noisy, 3 and 6 months pooled) and reported on
**test seeds 11–20**. A test fails if the production settings in `dashboard.py` stop
matching the dev choice.

### Choosing the settings (dev seeds)

| Share on schedule | Min payments | TP | FP | FN | Precision | Recall | F1 |
|---|---|---|---|---|---|---|---|
| 0.6 | 3 | 154 | 20 | 26 | 0.89 | 0.86 | 0.87 |
| **0.7** | **3** | 152 | 5 | 28 | 0.97 | 0.84 | **0.90** |
| 0.8 | 3 | 146 | 4 | 34 | 0.97 | 0.81 | 0.88 |
| 0.9 | 3 | 138 | 3 | 42 | 0.98 | 0.77 | 0.86 |
| 1.0 | 3 | 135 | 3 | 45 | 0.98 | 0.75 | 0.85 |
| 0.7 | 4 | 96 | 3 | 84 | 0.97 | 0.53 | 0.69 |

(The full table, with every share for 4 payments, is printed by the command.)
Requiring 4 payments halves recall on 3-month histories, so 3 it is.

### Results (test seeds, never used for a decision)

| Data | Method | Precision | Recall | F1 |
|---|---|---|---|---|
| 6 months, clean | **This rule** | 0.94 | 1.00 | 0.97 |
| | median window + gap CV ≤ 0.1 | 0.99 | 1.00 | 0.99 |
| | same merchant on ≥ 3 days (no gap test) | 0.27 | 1.00 | 0.43 |
| 6 months, noisy | **This rule** | **0.93** | **0.93** | **0.93** |
| | median window + gap CV ≤ 0.1 | 0.98 | 0.60 | 0.74 |
| | median window + gap CV ≤ 0.25 | 0.93 | 0.70 | 0.80 |
| | same merchant on ≥ 3 days | 0.27 | 1.00 | 0.43 |
| 3 months, noisy | **This rule** | 0.91 | 0.70 | 0.79 |
| | median window + gap CV ≤ 0.25 | 0.86 | 0.71 | 0.78 |
| | same merchant on ≥ 3 days | 0.31 | 0.77 | 0.44 |

(CV = standard deviation of the gaps divided by their mean.)

What this says:
- **The gap test is what makes it work.** Without it ("seen 3+ times"), almost 3 of 4
  detections are everyday merchants.
- On clean data a strict standard-deviation rule is slightly better. On noisy data with
  missed payments it misses 40% of real series, while the share rule keeps 93%. Real bank
  data looks more like the noisy case.
- **3 months of noisy data is hard.** A monthly bill has about 3 payments in 3 months. Miss
  one and only 2 are left, which no rule can call recurring. Most of the misses there are
  of this kind.
- About **0.6 false series per user**. On the demo user that is **Costco Wholesale**:
  visits 28, 62, 36 and 27 days apart look like "monthly, one month skipped" (3 of 4 gaps
  on schedule = 75%). Arguably a person would call that a monthly Costco run too. The API
  test documents it.

### An idea that was tested and not adopted

Subscriptions usually cost the same each time and grocery runs don't, so I tried also
requiring stable amounts (coefficient of variation of the amounts ≤ 0.15–0.5). On dev
seeds the best version moved F1 from 0.902 to 0.905. It removed a few false positives but
also dropped real variable bills (the seasonal electricity bill). One more tuned parameter
for that gain is not worth it, so it is not in the code. With real data, where some
subscriptions have exactly fixed prices, it might be worth revisiting.

## Tests

- `tests/test_recurring.py` (19 cases): key normalisation, prefix folding (and *not*
  merging "uber trip" with "uber eats"), location suffixes without a bare description,
  each period, a missed week tolerated, erratic gaps with a median of 30 rejected, random
  shopping rejected, month-end dates, too few payments, same-day duplicates,
  income/expense separation, recent price used, weekly monthly cost, active vs overdue.
- `tests/test_recurring_api.py` (6): auth, all planted series found on the demo user
  (plus the one documented false positive), field values, monthly totals, per-user
  isolation, most common category.
- `tests/test_evaluate_recurring.py` (1): production settings = dev choice.
- `frontend/src/subscriptions.test.ts` (8): days between dates (including across a
  daylight-saving change), labels, the coming-up window, charges in 30 days (weekly
  repeats, monthly once, overdue none).

## Limitations

- Synthetic data only (see above). Real descriptions are messier, for example "PAYPAL
  *NETFLIX", where the useful words are not first.
- Merchants sharing their first two words merge.
- No user feedback yet: you can't mark a detected series as "not a subscription" or
  "cancelled". That would need a small table of user decisions.
- Twice-monthly payments (1st and 15th) have gaps of 14–17 days and are usually found as
  "every 2 weeks" (when 70% of gaps fall in 12–16 days), which drifts against the calendar. Quarterly payments are not
  detected at all.
- "Today" for `status` is the server's date (UTC), as for the forecast.
