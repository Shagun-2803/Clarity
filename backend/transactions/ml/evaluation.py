"""Metrics for judging the category classifier (pure Python, no ML libraries)."""
from __future__ import annotations

from typing import Callable, Hashable, Iterable, Sequence


def _check(y_true: Sequence, y_pred: Sequence) -> None:
    if len(y_true) != len(y_pred):
        raise ValueError("y_true and y_pred must have the same length")
    if not y_true:
        raise ValueError("cannot score zero predictions")


def accuracy(y_true: Sequence, y_pred: Sequence) -> float:
    """Share of predictions that are exactly right."""
    _check(y_true, y_pred)
    return sum(t == p for t, p in zip(y_true, y_pred)) / len(y_true)


def top_k_accuracy(y_true: Sequence, ranked: Sequence[Sequence], k: int) -> float:
    """Share of cases where the true label is among the first k ranked guesses.

    This matches the UI, which shows three suggestions: a hit in the top 3 is
    still one click for the user.
    """
    _check(y_true, ranked)
    return sum(t in r[:k] for t, r in zip(y_true, ranked)) / len(y_true)


def confusion_matrix(y_true: Sequence, y_pred: Sequence, labels: Sequence) -> list[list[int]]:
    """matrix[i][j] = how many items of true class labels[i] were predicted as labels[j]."""
    _check(y_true, y_pred)
    index = {label: i for i, label in enumerate(labels)}
    matrix = [[0] * len(labels) for _ in labels]
    for t, p in zip(y_true, y_pred):
        matrix[index[t]][index[p]] += 1
    return matrix


def per_class_metrics(y_true: Sequence, y_pred: Sequence, labels: Sequence) -> dict:
    """Precision, recall and F1 for each class.

    precision = TP / (TP + FP)   "when it says Dining, how often is it Dining?"
    recall    = TP / (TP + FN)   "of all real Dining, how much did it find?"
    f1        = harmonic mean of the two (0 when both are 0)
    """
    _check(y_true, y_pred)
    result = {}
    for label in labels:
        tp = sum(t == label and p == label for t, p in zip(y_true, y_pred))
        fp = sum(t != label and p == label for t, p in zip(y_true, y_pred))
        fn = sum(t == label and p != label for t, p in zip(y_true, y_pred))
        precision = tp / (tp + fp) if tp + fp else 0.0
        recall = tp / (tp + fn) if tp + fn else 0.0
        f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
        result[label] = {"precision": precision, "recall": recall, "f1": f1, "support": tp + fn}
    return result


def chronological_split(items: Iterable, key: Callable, train_fraction: float):
    """Oldest items for training, newest for testing.

    A random split would let the model "see the future" (e.g. train on
    December's Netflix charge, test on November's), which overstates accuracy
    compared with how the feature is really used.
    """
    if not 0 < train_fraction < 1:
        raise ValueError("train_fraction must be between 0 and 1")
    ordered = sorted(items, key=key)
    cut = round(len(ordered) * train_fraction)
    return ordered[:cut], ordered[cut:]


def prequential(stream: Iterable[tuple[Sequence[str], Hashable]], model_factory: Callable) -> dict:
    """Online ("test-then-train") evaluation in time order.

    For each transaction: predict with everything learned so far, score it,
    then learn the true label, exactly what happens when a user accepts or
    corrects a suggestion. The very first item is skipped (no model yet).
    A miss on a category the model has never seen is counted separately,
    because no classifier can predict a class it does not know.
    """
    model = model_factory()
    predicted = correct = first_seen_errors = 0
    for tokens, label in stream:
        top = model.top_k(tokens, k=1)
        if top:
            predicted += 1
            if top[0][0] == label:
                correct += 1
            elif label not in model.doc_count:
                first_seen_errors += 1
        model.add(tokens, label)
    return {
        "predicted": predicted,
        "correct": correct,
        "accuracy": correct / predicted if predicted else 0.0,
        "first_seen_errors": first_seen_errors,
    }
