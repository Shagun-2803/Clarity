"""Unit tests for the classifier evaluation helpers."""
import pytest

from transactions.ml.evaluation import (
    accuracy, chronological_split, confusion_matrix, per_class_metrics, prequential,
    top_k_accuracy,
)
from transactions.ml.naive_bayes import MultinomialNB


def test_accuracy():
    assert accuracy(["a", "b", "c", "a"], ["a", "b", "a", "a"]) == 0.75


def test_accuracy_of_nothing_is_an_error():
    with pytest.raises(ValueError):
        accuracy([], [])


def test_accuracy_needs_equal_lengths():
    with pytest.raises(ValueError):
        accuracy(["a"], ["a", "b"])


def test_confusion_matrix_rows_are_true_columns_are_predicted():
    true = ["cat", "cat", "dog", "dog", "dog"]
    pred = ["cat", "dog", "dog", "dog", "cat"]
    assert confusion_matrix(true, pred, labels=["cat", "dog"]) == [[1, 1],
                                                                   [1, 2]]


def test_confusion_matrix_total_and_diagonal():
    true = ["a", "b", "c", "a"]
    pred = ["a", "c", "c", "b"]
    m = confusion_matrix(true, pred, labels=["a", "b", "c"])
    assert sum(map(sum, m)) == 4
    assert sum(m[i][i] for i in range(3)) == 2  # diagonal = correct predictions


def test_per_class_metrics():
    true = ["a", "a", "b", "b"]
    pred = ["a", "b", "b", "b"]
    metrics = per_class_metrics(true, pred, labels=["a", "b"])
    # a: precision 1/1, recall 1/2 ; b: precision 2/3, recall 2/2
    assert metrics["a"] == pytest.approx({"precision": 1.0, "recall": 0.5, "f1": 2 / 3,
                                          "support": 2})
    assert metrics["b"]["precision"] == pytest.approx(2 / 3)
    assert metrics["b"]["recall"] == pytest.approx(1.0)


def test_per_class_metrics_never_predicted_class_has_zero_precision():
    metrics = per_class_metrics(["a", "b"], ["a", "a"], labels=["a", "b"])
    assert metrics["b"] == {"precision": 0.0, "recall": 0.0, "f1": 0.0, "support": 1}


def test_top_k_accuracy():
    ranked = [["a", "b", "c"], ["b", "a", "c"], ["c", "b", "a"]]
    assert top_k_accuracy(["a", "a", "a"], ranked, k=1) == pytest.approx(1 / 3)
    assert top_k_accuracy(["a", "a", "a"], ranked, k=2) == pytest.approx(2 / 3)
    assert top_k_accuracy(["a", "a", "a"], ranked, k=3) == 1.0


def test_chronological_split_never_trains_on_the_future():
    items = [(5, "e"), (1, "a"), (3, "c"), (2, "b"), (4, "d")]
    train, test = chronological_split(items, key=lambda x: x[0], train_fraction=0.6)
    assert [x[1] for x in train] == ["a", "b", "c"]
    assert [x[1] for x in test] == ["d", "e"]


def test_chronological_split_validates_fraction():
    with pytest.raises(ValueError):
        chronological_split([1, 2], key=lambda x: x, train_fraction=1.0)


def test_prequential_predicts_before_learning():
    stream = [(["coffee"], "Dining"), (["coffee"], "Dining"), (["fuel"], "Transport"),
              (["fuel"], "Transport"), (["coffee"], "Dining")]
    result = prequential(stream, MultinomialNB)
    # #1 no model yet (skipped); #2 Dining correct; #3 only Dining known -> wrong;
    # #4 'fuel' now seen with Transport -> correct; #5 correct.
    assert result["predicted"] == 4
    assert result["correct"] == 3
    assert result["accuracy"] == pytest.approx(0.75)
    assert result["first_seen_errors"] == 1  # the miss on #3 was a never-seen category
