"""python manage.py evaluate_classifier  -  reproducible evaluation of the Naive Bayes model.

Uses the seeded demo-data generator directly (no database), so the numbers in
docs/category-classifier.md can be regenerated exactly. Output is Markdown
(ASCII only, so it prints on a Windows console too).

Protocol, to avoid tuning on the test data:
  * dev seeds 1-10   -> choose the smoothing constant alpha
  * test seeds 11-20 -> report accuracy with that alpha (never used for choices)
  * seed 42          -> one detailed example run (confusion matrix, mistakes)
Within every seed: train on the oldest 2/3 of transactions, test on the newest 1/3.
"""
import statistics
import time
from collections import Counter
from datetime import date

from django.core.management.base import BaseCommand

from transactions.demo_data import CATEGORIES, generate
from transactions.ml.evaluation import (
    accuracy, chronological_split, confusion_matrix, per_class_metrics, prequential,
    top_k_accuracy,
)
from transactions.ml.naive_bayes import MultinomialNB, tokenize
from transactions.suggestions import ALPHA

END = date(2026, 12, 20)
ALPHAS = (0.05, 0.1, 0.25, 0.5, 1.0, 2.0)
DEV_SEEDS = range(1, 11)
TEST_SEEDS = range(11, 21)
SHORT = {"Health & Fitness": "Health", "Entertainment": "Entertain.", "Subscriptions": "Subscr."}


def holdout(rows, alpha=ALPHA, use_type=True, train_fraction=2 / 3):
    train, test = chronological_split(rows, key=lambda r: r.date, train_fraction=train_fraction)
    kind = (lambda r: r.transaction_type) if use_type else (lambda r: None)
    model = MultinomialNB.fit(((tokenize(r.description), r.category, kind(r)) for r in train),
                              alpha=alpha)
    ranked = [[c for c, _ in model.top_k(tokenize(r.description), k=3, kind=kind(r))]
              for r in test]
    y_true = [r.category for r in test]
    y_pred = [r[0] for r in ranked]
    majority = Counter(r.category for r in train).most_common(1)[0][0]
    return {
        "train": len(train), "test": len(test), "y_true": y_true, "y_pred": y_pred,
        "accuracy": accuracy(y_true, y_pred),
        "top3": top_k_accuracy(y_true, ranked, k=3),
        "baseline": accuracy(y_true, [majority] * len(test)), "majority": majority,
        "mistakes": [(x.description, x.category, rank) for x, rank in zip(test, ranked)
                     if rank[0] != x.category],
    }


def mean_sd(values):
    return f"{statistics.mean(values):.1%} +/- {statistics.stdev(values):.1%}"


class Command(BaseCommand):
    help = "Evaluate the category classifier on seeded demo data and print Markdown tables."

    def handle(self, *args, **opts):
        out = self.stdout.write
        data = {s: generate(end=END, months=6, seed=s) for s in [*DEV_SEEDS, *TEST_SEEDS, 42]}

        # 1. Choose alpha on the dev seeds only.
        out("## 1. Choosing alpha (dev seeds 1-10)\n")
        out("| alpha | Accuracy | Top-3 |\n|---|---|---|")
        dev = {}
        for alpha in ALPHAS:
            runs = [holdout(data[s], alpha=alpha) for s in DEV_SEEDS]
            accs = [r["accuracy"] for r in runs]
            dev[alpha] = (statistics.mean(accs), statistics.stdev(accs) / len(accs) ** 0.5)
            out(f"| {alpha} | {mean_sd(accs)} | {mean_sd([r['top3'] for r in runs])} |")
        # One-standard-error rule: the differences between small alphas are within
        # noise, so take the largest (most smoothed, most cautious) alpha whose mean
        # is within one standard error of the best mean.
        best = max(ALPHAS, key=lambda a: dev[a][0])
        threshold = dev[best][0] - dev[best][1]
        chosen = max(a for a in ALPHAS if dev[a][0] >= threshold)
        out(f"\nBest mean: alpha = {best} ({dev[best][0]:.1%}, standard error "
            f"{dev[best][1]:.1%}). Largest alpha within one standard error "
            f"(>= {threshold:.1%}): **{chosen}**. Production uses ALPHA = {ALPHA}"
            f"{' (matches)' if chosen == ALPHA else ' (DIFFERENT: update suggestions.ALPHA)'}.\n")

        # 2. Report on test seeds the choice never saw.
        out("## 2. Results on held-out test seeds 11-20\n")
        out("| Variant | Accuracy | Top-3 |\n|---|---|---|")
        variants = [(f"Naive Bayes, alpha = {ALPHA}, with type (production)", {}),
                    (f"Naive Bayes, alpha = {ALPHA}, text only", {"use_type": False}),
                    ("Naive Bayes, alpha = 1 (textbook default)", {"alpha": 1.0})]
        for title, kwargs in variants:
            runs = [holdout(data[s], **kwargs) for s in TEST_SEEDS]
            out(f"| {title} | {mean_sd([r['accuracy'] for r in runs])} | "
                f"{mean_sd([r['top3'] for r in runs])} |")
        out(f"| Baseline: most common training category | "
            f"{mean_sd([holdout(data[s])['baseline'] for s in TEST_SEEDS])} | |\n")

        # 3. One detailed run.
        r = holdout(data[42])
        out(f"## 3. Detailed run (seed 42, {len(data[42])} transactions, alpha = {ALPHA})\n")
        out(f"Train: oldest {r['train']}; test: newest {r['test']}. "
            f"Accuracy {r['accuracy']:.1%}, top-3 {r['top3']:.1%}, "
            f"baseline ('{r['majority']}') {r['baseline']:.1%}.\n")
        labels = [c for c in CATEGORIES if c in set(r["y_true"]) | set(r["y_pred"])]
        out("| Category | Precision | Recall | F1 | Support |\n|---|---|---|---|---|")
        for label, m in per_class_metrics(r["y_true"], r["y_pred"], labels).items():
            out(f"| {label} | {m['precision']:.2f} | {m['recall']:.2f} | {m['f1']:.2f} | "
                f"{m['support']} |")
        out("\nConfusion matrix (rows = true category, columns = predicted; '.' = 0):\n")
        names = [SHORT.get(label, label) for label in labels]
        out("| true \\ predicted | " + " | ".join(names) + " |")
        out("|---" * (len(labels) + 1) + "|")
        for name, row in zip(names, confusion_matrix(r["y_true"], r["y_pred"], labels)):
            out(f"| **{name}** | " + " | ".join(str(v) if v else "." for v in row) + " |")
        if r["mistakes"]:
            out("\nMistakes (description: true -> predicted; top-3):\n")
            for description, true, top3 in r["mistakes"]:
                out(f"- `{description}`: {true} -> {top3[0]} (top-3: {', '.join(top3)})")

        # 4. Online learning, as in the app.
        stream = [(tokenize(x.description), x.category) for x in data[42]]
        p = prequential(stream, lambda: MultinomialNB(alpha=ALPHA))
        out("\n## 4. Online (test-then-train) evaluation, seed 42\n")
        out(f"Each transaction predicted in date order, then learned: {p['correct']}/"
            f"{p['predicted']} = **{p['accuracy']:.1%}** correct. {p['first_seen_errors']} of the "
            f"misses were a category appearing for the first time (unpredictable by design).\n")

        # 5. Cost of training per request.
        out("## 5. Training cost per request (train + one prediction)\n")
        out("| Transactions | Time |\n|---|---|")
        for months in (6, 60, 240):
            rows = generate(end=END, months=months, seed=1)
            started = time.perf_counter()
            model = MultinomialNB.fit((tokenize(x.description), x.category, x.transaction_type)
                                      for x in rows)
            model.top_k(tokenize("uber eats order"), kind="EXPENSE")
            out(f"| {len(rows)} | {(time.perf_counter() - started) * 1000:.1f} ms |")
