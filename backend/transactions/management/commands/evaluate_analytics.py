"""python manage.py evaluate_analytics  -  reproducible evaluation of forecasts and anomalies.

Same protocol as evaluate_classifier: settings are chosen on dev seeds 1-10 and
reported on test seeds 11-20, which are never used for a decision. Uses
demo_data.generate() directly (no database). ASCII-only Markdown output.
"""
import statistics
from collections import Counter
from datetime import date

from django.core.management.base import BaseCommand

from transactions import dashboard
from transactions.analytics.anomalies import find_anomalies
from transactions.analytics.forecast import backtest, mae
from transactions.analytics.monthly import monthly_series
from transactions.demo_data import ANOMALIES, generate

END = date(2026, 12, 20)
DEV_SEEDS = range(1, 11)
TEST_SEEDS = range(11, 21)
FIXED_PAIRS = [(a, b) for a in (0.1, 0.2, 0.3, 0.5) for b in (0.05, 0.1, 0.2)]
THRESHOLDS = (3.0, 3.5, 4.0, 5.0)
ANOMALY_DESCRIPTIONS = {a.description for a in ANOMALIES}


def expense_series(seed, months):
    rows = [(r.date, r.category, r.amount) for r in generate(END, months, seed)
            if r.transaction_type == "EXPENSE"]
    return monthly_series(rows, today=END)["series"]


def pooled_mae(series_by_category, method):
    """MAE over every (category, month) point of a rolling backtest, min_train = 3."""
    actual, predicted = [], []
    for history in series_by_category.values():
        if method == "holt_fitted":
            points = [(p["actual"], p["holt"]) for p in backtest(history, 3)]
        elif isinstance(method, tuple):
            points = [(p["actual"], p["holt"]) for p in backtest(history, 3, *method)]
        else:
            points = [(history[t], baseline(history[:t], method)) for t in range(3, len(history))]
        actual += [a for a, _ in points]
        predicted += [p for _, p in points]
    return mae(actual, predicted)


def baseline(past, method):
    if method == "last_month":
        return past[-1]
    if method == "mean_all":
        return sum(past) / len(past)
    if method == "mean_last_3":
        return sum(past[-3:]) / len(past[-3:])
    raise ValueError(method)


def label(method):
    if method == "holt_fitted":
        return "Holt, alpha/beta fitted per series"
    if isinstance(method, tuple):
        return f"Holt, fixed alpha={method[0]}, beta={method[1]}"
    return {"last_month": "Baseline: same as last month",
            "mean_all": "Baseline: mean of all past months",
            "mean_last_3": "Baseline: mean of last 3 months"}[method]


def anomaly_counts(seeds, log, threshold, collect_fp=None):
    tp = fp = fn = 0
    for seed in seeds:
        expenses = [r for r in generate(END, 6, seed) if r.transaction_type == "EXPENSE"]
        result = find_anomalies(expenses, value=lambda r: r.amount, group=lambda r: r.category,
                                threshold=threshold, min_count=8, log=log)
        flagged = {id(a["item"]) for a in result["anomalies"]}
        for r in expenses:
            truth = r.description in ANOMALY_DESCRIPTIONS
            hit = id(r) in flagged
            tp += truth and hit
            fp += hit and not truth
            fn += truth and not hit
            if hit and not truth and collect_fp is not None:
                collect_fp[(r.category, r.description.split(" #")[0])] += 1
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


class Command(BaseCommand):
    help = "Evaluate the spending forecast and anomaly detection on seeded demo data."

    def handle(self, *args, **opts):
        out = self.stdout.write
        holt_methods = ["holt_fitted", *FIXED_PAIRS]
        baselines = ["last_month", "mean_last_3", "mean_all"]

        # ---------------- forecast ----------------
        out("# Forecast: rolling backtest of monthly spending per category\n")
        out("18 months of data per seed (about 16 complete months); every month from the 4th "
            "on is forecast from the months before it only. Score = MAE in dollars over all "
            "(category, month) points.\n")
        dev = {m: [pooled_mae(expense_series(s, 18), m) for s in DEV_SEEDS]
               for m in holt_methods + baselines}
        out("## Dev seeds 1-10\n\n| Method | MAE ($) |\n|---|---|")
        for m in holt_methods + baselines:
            out(f"| {label(m)} | {statistics.mean(dev[m]):.2f} +/- {statistics.stdev(dev[m]):.2f} |")
        chosen = min(holt_methods, key=lambda m: statistics.mean(dev[m]))
        production = ("holt_fitted" if dashboard.FORECAST_ALPHA is None
                      else (dashboard.FORECAST_ALPHA, dashboard.FORECAST_BETA))
        out(f"\nChosen on dev: **{label(chosen)}**. Production: {label(production)}"
            f"{' (matches)' if chosen == production else ' (DIFFERENT: update dashboard.py)'}.\n")

        for months, title in ((18, "18 months of data"), (6, "6 months of data, as in the app")):
            out(f"## Test seeds 11-20, {title}\n\n| Method | MAE ($) |\n|---|---|")
            for m in ["holt_fitted", production] + baselines if production != "holt_fitted" \
                    else ["holt_fitted"] + baselines:
                scores = [pooled_mae(expense_series(s, months), m) for s in TEST_SEEDS]
                out(f"| {label(m)} | {statistics.mean(scores):.2f} +/- "
                    f"{statistics.stdev(scores):.2f} |")
            out("")

        # ---------------- anomalies ----------------
        out("# Anomalies: robust z-score per category\n")
        out("Ground truth: the 3 outliers planted by the generator in each dataset. Any other "
            "flag counts as a false positive, even if a human might also find it unusual.\n")
        out("## Dev seeds 1-10 (30 planted anomalies)\n")
        out("| Scale | Threshold | TP | FP | FN | Precision | Recall | F1 |")
        out("|---|---|---|---|---|---|---|---|")
        best = None
        for log in (True, False):
            for threshold in THRESHOLDS:
                c = anomaly_counts(DEV_SEEDS, log, threshold)
                out(f"| {'log' if log else 'raw'} | {threshold} | {c['tp']} | {c['fp']} | "
                    f"{c['fn']} | {c['precision']:.2f} | {c['recall']:.2f} | {c['f1']:.2f} |")
                key = (c["f1"], threshold)  # ties -> the stricter threshold
                if best is None or key > best[0]:
                    best = (key, log, threshold)
        _, best_log, best_threshold = best
        prod = (dashboard.ANOMALY_LOG_SCALE, dashboard.ANOMALY_THRESHOLD)
        out(f"\nChosen on dev (best F1): **{'log' if best_log else 'raw'} scale, threshold "
            f"{best_threshold}**. Production: {'log' if prod[0] else 'raw'}, {prod[1]}"
            f"{' (matches)' if (best_log, best_threshold) == prod else ' (DIFFERENT)'}.\n")

        false_positives = Counter()
        c = anomaly_counts(TEST_SEEDS, prod[0], prod[1], collect_fp=false_positives)
        out("## Test seeds 11-20 with the production setting\n")
        out(f"TP {c['tp']}, FP {c['fp']}, FN {c['fn']}: precision **{c['precision']:.2f}**, "
            f"recall **{c['recall']:.2f}**, F1 {c['f1']:.2f}.\n")
        out("Most common false positives (category / merchant: count):\n")
        for (category, merchant), n in false_positives.most_common(6):
            out(f"- {category} / {merchant}: {n}")
