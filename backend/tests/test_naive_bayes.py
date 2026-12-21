"""Unit tests for the from-scratch multinomial Naive Bayes classifier (pure Python)."""
import math
from fractions import Fraction

import pytest

from transactions.ml.naive_bayes import MultinomialNB, tokenize


# --- tokenizer ----------------------------------------------------------------

@pytest.mark.parametrize("text,expected", [
    ("TRADER JOE'S #552", ["trader", "joe"]),          # lowercase, drop 's' and numbers
    ("UBER *TRIP 8F2K", ["uber", "trip"]),              # '8f2k' mixes digits: dropped pieces
    ("PG&E ELECTRIC BILL", ["pg", "electric", "bill"]),
    ("Café   Rouge", ["café", "rouge"]),                 # non-ASCII letters kept
    ("  ", []),
    ("1234 5678", []),
])
def test_tokenize(text, expected):
    assert tokenize(text) == expected


# --- transaction type as a separate categorical feature --------------------------

def test_kind_is_independent_of_description_length():
    """One value per document, so its probability must not be divided by word counts.

    Both classes saw 'EXPENSE' twice; A has long descriptions, B short ones. For a
    description with no known words the answer must be 50/50. (A pseudo-word
    '__type_expense' would favour B, because B has fewer tokens to share it with.)
    """
    model = MultinomialNB()
    for _ in range(2):
        model.add(["one", "two", "three", "four", "five"], "A", kind="EXPENSE")
        model.add(["six"], "B", kind="EXPENSE")
    probs = model.predict_proba(["unknown"], kind="EXPENSE")
    assert probs["A"] == pytest.approx(0.5)


def test_kind_likelihood_is_laplace_smoothed_over_kinds():
    model = MultinomialNB(alpha=1.0)
    model.add(["pay"], "Salary", kind="INCOME")
    model.add(["coffee"], "Dining", kind="EXPENSE")
    model.add(["coffee"], "Dining", kind="EXPENSE")
    # P(INCOME|Salary) = (1+1)/(1+2) = 2/3 ; P(INCOME|Dining) = (0+1)/(2+2) = 1/4
    # with priors 1/3, 2/3:  Salary 2/9 vs Dining 1/6  ->  P(Salary) = (2/9)/(2/9+1/6) = 4/7
    assert model.predict_proba(["nothing"], kind="INCOME")["Salary"] == pytest.approx(4 / 7)


def test_unknown_kind_is_ignored(tiny):
    assert tiny.predict_proba(["joe"], kind="SOMETHING") == tiny.predict_proba(["joe"])


def test_remove_undoes_add_with_kind(tiny):
    before = tiny.state()
    tiny.add(["joe"], "Dining", kind="EXPENSE")
    tiny.remove(["joe"], "Dining", kind="EXPENSE")
    assert tiny.state() == before


# --- the worked example from docs/category-classifier.md ---------------------

@pytest.fixture
def tiny():
    """Groceries: 'whole foods', 'trader joe'.  Dining: 'joe pizza'.  alpha = 1."""
    return MultinomialNB.fit([
        (["whole", "foods"], "Groceries"),
        (["trader", "joe"], "Groceries"),
        (["joe", "pizza"], "Dining"),
    ], alpha=1.0)


def test_hand_computed_posterior_for_joe(tiny):
    # Vocabulary has 5 words. Groceries has 4 tokens, Dining 2.
    # P(G) = 2/3, P(joe|G) = (1+1)/(4+5) = 2/9  -> 4/27
    # P(D) = 1/3, P(joe|D) = (1+1)/(2+5) = 2/7  -> 2/21
    # P(G|joe) = (4/27) / (4/27 + 2/21) = 14/23
    probs = tiny.predict_proba(["joe"])
    assert probs["Groceries"] == pytest.approx(float(Fraction(14, 23)))
    assert probs["Dining"] == pytest.approx(float(Fraction(9, 23)))


def test_hand_computed_posterior_for_pizza(tiny):
    # P(pizza|G) = (0+1)/9 -> 2/3 * 1/9 = 2/27 ;  P(pizza|D) = 2/7 -> 2/21
    # P(D|pizza) = (2/21) / (2/27 + 2/21) = 9/16
    assert tiny.predict_proba(["pizza"])["Dining"] == pytest.approx(9 / 16)


def test_laplace_smoothing_keeps_unseen_words_from_zeroing_a_class(tiny):
    # 'pizza' never appeared with Groceries, yet Groceries keeps a non-zero probability.
    assert tiny.predict_proba(["pizza"])["Groceries"] > 0


def test_unknown_words_are_ignored_so_priors_decide(tiny):
    probs = tiny.predict_proba(["spaceship"])
    assert probs["Groceries"] == pytest.approx(2 / 3)
    assert probs["Dining"] == pytest.approx(1 / 3)


def test_log_probabilities_match_formula(tiny):
    expected = math.log(2 / 3) + math.log(2 / 9)
    assert tiny.joint_log_likelihood(["joe"])["Groceries"] == pytest.approx(expected)


def test_repeated_words_count_multiple_times(tiny):
    once = tiny.predict_proba(["joe"])["Groceries"]
    twice = tiny.predict_proba(["joe", "joe"])["Groceries"]
    # (2/9)/(2/7) < 1, so each extra 'joe' only matters relative to the prior;
    # posterior ratio G:D for n copies is (2/3)(2/9)^n : (1/3)(2/7)^n
    ratio = (2 * (2 / 9) ** 2) / ((2 / 7) ** 2)
    assert twice == pytest.approx(ratio / (1 + ratio))
    assert twice < once


# --- general behaviour --------------------------------------------------------

def test_probabilities_sum_to_one(tiny):
    assert sum(tiny.predict_proba(["joe", "whole", "pizza"]).values()) == pytest.approx(1.0)


def test_top_k_is_sorted_and_limited():
    model = MultinomialNB.fit([(["a"], "A"), (["b"], "B"), (["c"], "C"), (["d"], "D")])
    top = model.top_k(["a"], k=3)
    assert len(top) == 3
    assert top[0][0] == "A"
    assert [p for _, p in top] == sorted((p for _, p in top), reverse=True)


def test_ties_are_broken_by_label_for_determinism():
    model = MultinomialNB.fit([(["x"], "B"), (["x"], "A")])
    assert [label for label, _ in model.top_k(["x"], k=2)] == ["A", "B"]


def test_empty_model_predicts_nothing():
    model = MultinomialNB()
    assert model.predict_proba(["anything"]) == {}
    assert model.top_k(["anything"]) == []


def test_long_documents_do_not_underflow():
    model = MultinomialNB.fit([(["coffee"], "Dining"), (["fuel"], "Transport")])
    probs = model.predict_proba(["coffee"] * 2000)  # product of 2000 small numbers -> 0.0 in floats
    assert probs["Dining"] == pytest.approx(1.0)
    assert all(math.isfinite(p) for p in probs.values())


def test_remove_exactly_undoes_add(tiny):
    before = tiny.state()
    tiny.add(["joe", "joe", "brand", "new"], "Dining")
    tiny.remove(["joe", "joe", "brand", "new"], "Dining")
    assert tiny.state() == before


def test_correction_moves_example_between_classes():
    """Relabelling an example (a user correcting a category) changes the prediction."""
    model = MultinomialNB.fit([(["amazon", "fresh"], "Shopping"), (["amazon", "book"], "Shopping"),
                               (["safeway"], "Groceries")])
    assert model.top_k(["amazon", "fresh"], k=1)[0][0] == "Shopping"
    model.remove(["amazon", "fresh"], "Shopping")
    model.add(["amazon", "fresh"], "Groceries")
    model.add(["amazon", "fresh"], "Groceries")
    assert model.top_k(["amazon", "fresh"], k=1)[0][0] == "Groceries"


def test_removing_unknown_example_is_an_error(tiny):
    with pytest.raises(ValueError):
        tiny.remove(["never", "seen"], "Dining")


def test_alpha_must_be_positive():
    with pytest.raises(ValueError):
        MultinomialNB(alpha=0)


def test_documents_without_tokens_still_count_for_the_prior():
    model = MultinomialNB.fit([([], "A"), ([], "A"), (["b"], "B")])
    assert model.predict_proba([])["A"] == pytest.approx(2 / 3)
