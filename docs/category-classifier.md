# Task 2: Category suggestions with a from-scratch Naive Bayes classifier

When you type a description in the "Add transaction" form, the app suggests the
three most likely categories with probabilities, for example
**Dining 99% · Groceries <1% · Shopping <1%**, and pre-selects the top one if it's
at least 60% sure. The model is trained **per user** on that user's own
categorised transactions, and it uses a corrected category from the very next
suggestion.

No ML library and no LLM API is involved. Everything is in
`backend/transactions/ml/naive_bayes.py`, about 150 lines of standard-library
Python.

```
POST /api/transactions/suggest-category/
{"description": "Uber Eats order", "transaction_type": "EXPENSE"}

200 {"suggestions": [{"category": 12, "category_name": "Dining", "probability": 0.9912},
                     {"category": 10, "category_name": "Groceries", "probability": 0.0031}, ...],
     "trained_on": 263}
```

| File | Role |
|---|---|
| `transactions/ml/naive_bayes.py` | Tokenizer and `MultinomialNB` (pure; no Django) |
| `transactions/ml/evaluation.py` | Accuracy, top-k accuracy, confusion matrix, precision/recall/F1, chronological split, online evaluation |
| `transactions/suggestions.py` | Loads the user's rows from the database, trains, returns the top 3 |
| `transactions/management/commands/evaluate_classifier.py` | Reproduces every number on this page |
| `frontend/src/suggestions.ts`, `components/TransactionForm.tsx` | Chips in the form, debounced requests |

---

## 1. The model

### Tokenising

```
"TRADER JOE'S #552 OAKLAND CA"  ->  ["trader", "joe", "oakland", "ca"]
```

The tokenizer takes runs of letters (any alphabet, so `café` works), lower-cases
them with `casefold()`, and drops 1-letter pieces (the `s` of `JOE'S`). **Numbers
are dropped completely.** Store numbers and card references (`#552`, `8F2K`)
change on every transaction, so they would only add noise to the vocabulary.

### Naive Bayes in one formula

We want the category `c` that is most probable given the words `w₁…wₙ`. Bayes'
rule gives

```
P(c | words) ∝ P(c) · P(words | c)
```

The **naive** assumption is that words are independent given the category, so
`P(words | c) = Π P(wᵢ | c)`. That's obviously false ("uber" and "eats" go
together), but the *ranking* of categories is usually still right, and it makes
training simply a matter of counting.

- **Prior:** `P(c) = N_c / N`, the share of the user's transactions in category c.
- **Likelihood (multinomial):** `P(w | c) = (count(w, c) + α) / (tokens_c + α·|V|)`.
  Here `count(w, c)` is how often word w appeared in category c, `tokens_c` is the
  total number of words in c, and `|V|` is the vocabulary size.

**Laplace (add-α) smoothing.** Without the `+α`, a word that never appeared
with Groceries would give `P(word | Groceries) = 0`. A single unfamiliar word
would then rule out the whole category. Adding α to every count (and `α·|V|` to
the denominator so the probabilities still sum to 1) avoids that. Words that
never appeared in *any* training transaction are ignored completely. They carry
no information about any class.

**Log probabilities.** Multiplying many numbers below 1 underflows to `0.0` in
floating point. A test multiplies 2,000 of them. So the model adds logs instead:

```
score(c) = log P(c) + Σ nᵥ · log P(w | c)        (nᵥ = times word w occurs)
```

**Back to probabilities (softmax with the log-sum-exp trick).**
`P(c | words) = e^score(c) / Σ e^score(k)`. `e^(−900)` is also `0.0`, so the
code subtracts the largest score first: `e^(score − max)`. That doesn't change
the ratios, and the best class gets `e^0 = 1`.

### A worked example (the same numbers are in `test_naive_bayes.py`)

Training data: Groceries = "whole foods", "trader joe"; Dining = "joe pizza"; α = 1.

- Vocabulary {whole, foods, trader, joe, pizza}: |V| = 5. Groceries has 4 tokens, Dining has 2.
- `P(G) = 2/3`, `P(joe | G) = (1+1)/(4+5) = 2/9`, giving `2/3 · 2/9 = 4/27`
- `P(D) = 1/3`, `P(joe | D) = (1+1)/(2+5) = 2/7`, giving `1/3 · 2/7 = 2/21`
- **`P(Groceries | "joe") = (4/27) / (4/27 + 2/21) = 14/23 ≈ 0.61`**

"joe" is relatively more common in Dining (1 of 2 tokens) than in Groceries
(1 of 4). Groceries still wins because of its larger prior. For "pizza" the
answer flips: `P(Dining | "pizza") = 9/16`.

### Transaction type is a separate feature, not a word

INCOME/EXPENSE is a strong hint (Salary is never an expense). My first version
appended a pseudo-word `__type_expense` to the tokens. **The evaluation showed it
slightly lowered accuracy**, and the reason is a nice detail. A word's
probability is `count / tokens_c`, so a token present in *every* transaction is
worth about `1 / (average description length)`. That makes it a hidden bonus for
categories with short descriptions.

Type has exactly one value per transaction, so the correct Naive Bayes
treatment is a **categorical** likelihood, added once per transaction:

```
P(type | c) = (transactions of c with that type + α) / (N_c + α·K)      K = 2 types
```

`test_kind_is_independent_of_description_length` reproduces the bug: with the
pseudo-word, two classes with the same type counts but different description
lengths don't come out 50/50. With the categorical feature, they do.

### Per-user training, and why there's no stored model

`suggestions.train_for_user()` runs **on every request**. It does one query for
the user's categorised `(description, type, category_id)` rows, then counts.

- **Per user by construction.** The query is filtered by `request.user`, and a
  test shows that bob's 10 "STARBUCKS" transactions never change alice's
  suggestions.
- **Corrections take effect immediately.** When the user changes a
  transaction's category, the next request trains on the corrected row. There's
  no saved model that could drift out of sync with the database (admin edits,
  bulk imports, `seed_demo`), and no cache to invalidate. A test PATCHes "Amazon
  Fresh" from Shopping to Groceries and checks that the suggestion flips.
- **Cost (measured by the command):** about 4 ms for 249 transactions, 44 ms
  for 2.7k, and about 180 ms for 10.9k. That's fine for a personal finance app
  (a heavy user has a few thousand transactions).
- **When I'd change it:** above ~10k rows per user, I would store the counts
  (the model is only counts) and update them incrementally on save. The class
  already supports this. `add()` and `remove()` are O(length of one
  description), and a test checks that `add` followed by `remove` restores the
  exact state. The trade-off is keeping that state consistent with the database.

---

## 2. Evaluation

Reproduce it with `python manage.py evaluate_classifier`. It uses
`demo_data.generate()` directly, so the numbers below are exact, except the
timings.

### Protocol (no peeking at the test data)

1. **Chronological split per dataset.** Train on the oldest ⅔ of transactions
   (about 4 months) and test on the newest ⅓ (about 2 months). A random split
   would let the model learn from December's Netflix charge to predict
   November's, which is easier than real use.
2. **α chosen on dev seeds 1–10 only.** Results are then reported on **test
   seeds 11–20**, which played no part in any decision.
3. **One-standard-error rule.** α = 0.05, 0.1 and 0.25 differ by less than the
   noise. So I take the *largest* (most smoothed, most cautious) α whose dev
   accuracy is within one standard error of the best.
4. **Baseline:** always predict the most common training category.

### Choosing α (dev seeds 1–10, mean ± standard deviation)

| α | Accuracy | Top-3 |
|---|---|---|
| 0.05 | 96.1% ± 4.3% | 97.3% ± 3.2% |
| 0.1 | 95.8% ± 4.1% | 97.3% ± 3.2% |
| **0.25** | **95.5% ± 4.1%** | 97.3% ± 3.2% |
| 0.5 | 94.1% ± 4.2% | 97.2% ± 3.2% |
| 1.0 | 90.6% ± 4.0% | 95.9% ± 3.1% |
| 2.0 | 87.5% ± 5.5% | 94.4% ± 2.5% |

Best mean: 0.05 (96.1%, standard error 1.4%). The largest α at or above 94.7%
is **0.25**, so production uses `ALPHA = 0.25`. `test_evaluate_command.py` fails
if the constant and the protocol's choice ever disagree.

**Why the textbook α = 1 is too much here.** In the seed-42 training set
|V| = 100 words, but the Rent category has only 16 tokens ("rent maple court
apartments" ×4). With α = 1, the denominator adds **100 imaginary tokens to 16
real ones**, so `P(rent | Rent)` is only 0.043. With α = 0.25 it's 0.104.
Smoothing that is large relative to a class's data flattens small classes the
most.

### Results on the held-out test seeds 11–20

| Variant | Accuracy | Top-3 |
|---|---|---|
| **Naive Bayes, α = 0.25, with type (production)** | **95.3% ± 2.7%** | **97.1% ± 2.0%** |
| Naive Bayes, α = 0.25, text only | 95.3% ± 2.7% | 97.1% ± 2.0% |
| Naive Bayes, α = 1 (textbook default) | 92.2% ± 3.6% | 96.2% ± 2.1% |
| Baseline: most common training category | 24.5% ± 2.8% | |

The type feature makes no difference on this data, because the words already
separate income from expense. It matters when the description says nothing
useful. The API test "monthly transfer" with type INCOME correctly suggests
Salary.

### Detailed run (seed 42: 263 transactions, 175 train / 88 test)

Accuracy **96.6%**, top-3 **98.9%**, baseline ("Transport") 15.9%.

| Category | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| Groceries | 1.00 | 1.00 | 1.00 | 20 |
| Dining | 1.00 | 0.95 | 0.97 | 19 |
| Transport | 0.88 | 1.00 | 0.93 | 14 |
| Shopping | 0.00 | 0.00 | 0.00 | 1 |
| Entertainment | 1.00 | 0.75 | 0.86 | 4 |
| Health & Fitness | 1.00 | 1.00 | 1.00 | 14 |
| Utilities | 1.00 | 1.00 | 1.00 | 7 |
| Subscriptions | 1.00 | 1.00 | 1.00 | 4 |
| Rent | 1.00 | 1.00 | 1.00 | 2 |
| Salary | 1.00 | 1.00 | 1.00 | 2 |
| Freelance | 1.00 | 1.00 | 1.00 | 1 |

**Confusion matrix** (rows = true category, columns = predicted; `.` = 0). The
diagonal is correct predictions:

| true \ predicted | Groceries | Dining | Transport | Shopping | Entertain. | Health | Utilities | Subscr. | Rent | Salary | Freelance |
|---|---|---|---|---|---|---|---|---|---|---|---|
| **Groceries** | 20 | . | . | . | . | . | . | . | . | . | . |
| **Dining** | . | 18 | 1 | . | . | . | . | . | . | . | . |
| **Transport** | . | . | 14 | . | . | . | . | . | . | . | . |
| **Shopping** | . | . | 1 | . | . | . | . | . | . | . | . |
| **Entertain.** | . | . | . | 1 | 3 | . | . | . | . | . | . |
| **Health** | . | . | . | . | . | 14 | . | . | . | . | . |
| **Utilities** | . | . | . | . | . | . | 7 | . | . | . | . |
| **Subscr.** | . | . | . | . | . | . | . | 4 | . | . | . |
| **Rent** | . | . | . | . | . | . | . | . | 2 | . | . |
| **Salary** | . | . | . | . | . | . | . | . | . | 2 | . |
| **Freelance** | . | . | . | . | . | . | . | . | . | . | 1 |

**All three mistakes are merchants the model had never seen:**

- `Ticketmaster concert DALY CITY CA`: Entertainment → Shopping (correct answer 3rd in top-3)
- `Anniversary dinner - Le Bernardin`: Dining → Transport (correct answer 2nd)
- `Best Buy`: Shopping → Transport (correct answer not in top-3)

With no known words, Naive Bayes can only fall back on the prior (Transport is
the most common category) and on location words like "daly city", which appear
in every category. Words like "concert" or "dinner" *could* tell a human the
answer, but the model has never seen them.

### Online evaluation (how the app actually behaves)

The test-then-train setup goes through seed 42 in date order. For each
transaction it predicts with everything learned so far, then learns the true
label, which is what happens when a user accepts or corrects a suggestion.
**220 / 262 = 84.0%** were correct, starting from an empty model. 10 of the 42
misses were a category appearing for the very first time, which no classifier
can predict. The rest are mostly first sightings of merchants in the early
weeks.

---

## 3. Honest limitations

- **The data is synthetic and easy.** Merchants repeat with consistent wording.
  Real bank descriptions are messier (truncated, all-caps codes like
  `SQ *BLUEBTL 4471`), so real accuracy would be lower. The method is sound, but
  the 95% figure applies to this generator, not to real banks.
- **New merchants are the weak spot,** as shown above. Possible improvements:
  character n-grams (so "bernardin" shares features with other restaurant
  names), dropping location words, or a shared model as a prior for new users.
- **Cold start.** A new user has no history, so they get no suggestions and the
  UI says so. A global model trained on all users would leak information between
  users, so I deliberately didn't build one.
- **Probabilities are overconfident.** The independence assumption counts
  correlated words ("uber" + "eats") as separate evidence. So 99% means "very
  likely", not a calibrated 99%. That's why auto-selection only happens at ≥ 60%,
  and the user always sees the alternatives.

## 4. Front-end behaviour

- Requests are sent 400 ms after the user stops typing. Each new keystroke
  **aborts** the previous request (`AbortController`). Each reply is stored with
  the input it answers, so a slow old reply can never show up for newer text.
- Suggestions only pre-select a category when `p ≥ 0.6` and the user hasn't
  picked one themselves (`autoSelectCategory`, unit tested).
- When the user saves with a different category, that saved transaction is the
  "correction". The next suggestion learns from it automatically.

## Also fixed in this task

- **Wrong default date east of UTC.** The form used `new Date().toISOString()`,
  which is the UTC date. In India (UTC+5:30), from midnight until 05:30 it
  defaulted to *yesterday*. `localDateString()` fixes it. Vitest runs with
  `TZ=Asia/Kolkata`, so the test also fails on UTC machines such as CI.
- **Test speed:** the suite took 119 s because Django hashes passwords with
  PBKDF2 (slow on purpose). A test-only fixture switches to a fast hasher, and
  the suite now takes about 9 s.
