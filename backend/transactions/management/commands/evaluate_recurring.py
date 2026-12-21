"""python manage.py evaluate_recurring  -  how well recurring payments are found.

Ground truth: the 8 monthly payments and the weekly class that demo_data plants.
Every other detected series is a false positive (the everyday merchants such as
Starbucks or Trader Joe's are the hard negatives: frequent, but irregular).

Two versions of each dataset:
  clean  - exactly as generated (perfectly regular dates).
  noisy  - about 8% of recurring payments missed, dates moved by up to +/-2 days
           (+/-1 for weekly) and bank-style suffixes ("#1234 OAKLAND CA") added.
           This noise is my own, added to make the test harder; it is synthetic too.

Settings are chosen on dev seeds 1-10 (noisy data) and reported on test seeds 11-20.
ASCII-only Markdown output.
"""
import random
import statistics
from dataclasses import replace
from datetime import date, timedelta

from django.core.management.base import BaseCommand

from transactions import dashboard
from transactions.analytics.recurring import (
    PERIODS, cluster_keys, find_recurring, group_key,
)
from transactions.demo_data import MONTHLY, WEEKLY_CLASS, bank_style, generate

END = date(2026, 12, 20)
DEV_SEEDS = range(1, 11)
TEST_SEEDS = range(11, 21)
TRUTH = {" ".join(group_key(b.description)): "monthly" for b in MONTHLY}
TRUTH[" ".join(group_key(WEEKLY_CLASS[0]))] = "weekly"
RECURRING_DESCRIPTIONS = {b.description for b in MONTHLY} | {WEEKLY_CLASS[0]}
SHARES = (0.6, 0.7, 0.8, 0.9, 1.0)
MIN_OCCURRENCES = (3, 4)


def dataset(seed, months, noisy):
    rows = generate(END, months, seed)
    if not noisy:
        return rows
    rng = random.Random(1000 + seed)
    out = []
    for r in rows:
        if r.description in RECURRING_DESCRIPTIONS:
            if rng.random() < 0.08:
                continue                                   # missed / skipped payment
            limit = 1 if r.description == WEEKLY_CLASS[0] else 2
            r = replace(r, date=r.date + timedelta(days=rng.randint(-limit, limit)),
                        description=bank_style(rng, r.description))
        if r.date <= END:
            out.append(r)
    return out


def detect_cv(max_cv):
    """Alternative rule: median gap in a window and coefficient of variation <= max_cv."""
    def detect(gaps):
        median_gap = statistics.median(gaps)
        for period in PERIODS:
            if period.low <= median_gap <= period.high:
                cv = statistics.pstdev(gaps) / statistics.mean(gaps)
                return {"period": period.name, "median_gap": median_gap, "share": 1.0} \
                    if cv <= max_cv else None
        return None
    return detect


def frequency_only(rows, min_occurrences):
    """Baseline: any merchant seen on >= min_occurrences distinct days is 'recurring'."""
    keys = {id(r): group_key(r.description) for r in rows}
    roots = cluster_keys(k for k in keys.values() if k)
    days = {}
    for r in rows:
        if keys[id(r)]:
            days.setdefault((r.transaction_type, roots[keys[id(r)]]), set()).add(r.date)
    return {" ".join(k): None for (_, k), d in days.items() if len(d) >= min_occurrences}


def detected(rows, min_occurrences, min_share=None, detect=None):
    found = find_recurring(rows, date=lambda r: r.date, description=lambda r: r.description,
                           amount=lambda r: r.amount, kind=lambda r: r.transaction_type,
                           today=END, min_occurrences=min_occurrences,
                           min_share=min_share or 0.8, detect=detect)
    return {s["key"]: s["period"] for s in found}


def score(predictions_per_seed):
    tp = fp = fn = 0
    for predicted in predictions_per_seed:
        for key, period in predicted.items():
            if key in TRUTH and (period is None or period == TRUTH[key]):
                tp += 1
            else:
                fp += 1
        fn += sum(key not in predicted for key in TRUTH)
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"tp": tp, "fp": fp, "fn": fn, "precision": precision, "recall": recall, "f1": f1}


def row(name, c):
    return (f"| {name} | {c['tp']} | {c['fp']} | {c['fn']} | {c['precision']:.2f} | "
            f"{c['recall']:.2f} | {c['f1']:.2f} |")


HEADER = "| Method | TP | FP | FN | Precision | Recall | F1 |\n|---|---|---|---|---|---|---|"


class Command(BaseCommand):
    help = "Evaluate recurring-payment detection on seeded demo data."

    def handle(self, *args, **opts):
        out = self.stdout.write
        out("# Recurring payments: detection on demo data\n")
        out(f"9 planted series per dataset ({len(MONTHLY)} monthly + 1 weekly). A detection "
            "counts as correct only with the right period.\n")

        out("## Dev seeds 1-10, noisy data, 3 and 6 months pooled\n")
        out(HEADER)
        dev_data = [dataset(s, m, True) for s in DEV_SEEDS for m in (3, 6)]
        best = None
        for min_occ in MIN_OCCURRENCES:
            for share in SHARES:
                c = score(detected(rows, min_occ, share) for rows in dev_data)
                out(row(f"share >= {share}, min {min_occ} payments", c))
                key = (round(c["f1"], 6), -min_occ, share)  # ties: detect sooner, stricter
                if best is None or key > best[0]:
                    best = (key, min_occ, share)
        _, best_occ, best_share = best
        prod = (dashboard.RECURRING_MIN_OCCURRENCES, dashboard.RECURRING_MIN_SHARE)
        out(f"\nChosen on dev: **share >= {best_share}, at least {best_occ} payments**. "
            f"Production: share >= {prod[1]}, at least {prod[0]}"
            f"{' (matches)' if (best_occ, best_share) == prod else ' (DIFFERENT: update dashboard.py)'}.\n")

        for months in (6, 3):
            for noisy in (False, True):
                data = [dataset(s, months, noisy) for s in TEST_SEEDS]
                out(f"## Test seeds 11-20, {months} months, {'noisy' if noisy else 'clean'}\n")
                out(HEADER)
                out(row(f"**Production rule** (share >= {prod[1]}, min {prod[0]})",
                        score(detected(r, prod[0], prod[1]) for r in data)))
                for max_cv in (0.1, 0.25):
                    out(row(f"Median window + gap CV <= {max_cv}",
                            score(detected(r, prod[0], detect=detect_cv(max_cv)) for r in data)))
                out(row(f"Baseline: same merchant on >= {prod[0]} days",
                        score(frequency_only(r, prod[0]) for r in data)))
                out("")
