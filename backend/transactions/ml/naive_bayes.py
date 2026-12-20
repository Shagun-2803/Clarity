"""Multinomial Naive Bayes for transaction descriptions, written from scratch.

Only the standard library is used, so every step can be explained:

1. tokenize()   "TRADER JOE'S #552"  ->  ["trader", "joe"]
2. counting     how often each word appears in each category
3. smoothing    Laplace (add-alpha) so an unseen word never gives probability 0
4. log space    sum of logs instead of a product of many small numbers
5. softmax      turn log scores back into probabilities that sum to 1

The model is just counts, so adding or removing one example is O(words in it).
See docs/category-classifier.md for the maths and a worked example.
"""
from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Hashable, Iterable, Sequence

# Runs of letters (any alphabet). Digits, punctuation and '_' split tokens.
_WORD = re.compile(r"[^\W\d_]+")


def tokenize(text: str) -> list[str]:
    """Lower-case words of 2+ letters. Numbers (store ids, card refs) are dropped."""
    return [w for w in _WORD.findall(text.casefold()) if len(w) >= 2]


def features(description: str, transaction_type: str | None = None) -> list[str]:
    """Tokens plus one pseudo-word for the transaction type.

    tokenize() never produces '_', so "__type_income" cannot collide with a real
    word. It lets the model learn that Salary goes with INCOME, Rent with EXPENSE.
    """
    tokens = tokenize(description)
    if transaction_type:
        tokens.append(f"__type_{transaction_type.lower()}")
    return tokens


class MultinomialNB:
    """Multinomial Naive Bayes with Laplace smoothing over hashable class labels.

    For a document d with word counts n_w and a class c:

        log P(c | d)  =  log P(c)  +  sum_w  n_w * log P(w | c)  -  log Z

        P(c)     = N_c / N                           (share of training docs)
        P(w | c) = (count(w, c) + alpha) / (tokens_c + alpha * |V|)

    where |V| is the vocabulary size (distinct words seen in training) and Z
    normalises the probabilities. Words never seen in training are ignored.
    """

    def __init__(self, alpha: float = 1.0):
        if alpha <= 0:
            raise ValueError("alpha must be > 0 (alpha = 0 lets one unseen word zero a class)")
        self.alpha = alpha
        self.doc_count: Counter = Counter()                    # N_c
        self.word_count: dict = defaultdict(Counter)           # count(w, c)
        self.token_total: Counter = Counter()                  # tokens_c
        self.vocabulary: Counter = Counter()                   # word -> total occurrences

    # -- training ------------------------------------------------------------------

    @classmethod
    def fit(cls, examples: Iterable[tuple[Sequence[str], Hashable]], alpha: float = 1.0):
        model = cls(alpha)
        for tokens, label in examples:
            model.add(tokens, label)
        return model

    def add(self, tokens: Sequence[str], label: Hashable) -> None:
        """Learn one more example (also used when a user corrects a category)."""
        counts = Counter(tokens)
        self.doc_count[label] += 1
        self.word_count[label].update(counts)
        self.token_total[label] += len(tokens)
        self.vocabulary.update(counts)

    def remove(self, tokens: Sequence[str], label: Hashable) -> None:
        """Forget one example. add() followed by remove() restores the exact state."""
        counts = Counter(tokens)
        if self.doc_count[label] < 1 or any(self.word_count[label][w] < n for w, n in counts.items()):
            raise ValueError(f"example was never added to class {label!r}")
        self.doc_count[label] -= 1
        self.word_count[label].subtract(counts)
        self.token_total[label] -= len(tokens)
        self.vocabulary.subtract(counts)
        # Drop zero entries so the vocabulary size and class list stay correct.
        self.word_count[label] = +self.word_count[label]
        self.vocabulary = +self.vocabulary
        if self.doc_count[label] == 0:
            del self.doc_count[label], self.word_count[label], self.token_total[label]

    # -- prediction ----------------------------------------------------------------

    @property
    def classes(self) -> list:
        return [c for c, n in self.doc_count.items() if n > 0]

    def joint_log_likelihood(self, tokens: Sequence[str]) -> dict:
        """log P(c) + sum_w n_w log P(w|c) for every class (not yet normalised)."""
        n_docs = sum(self.doc_count.values())
        vocab_size = len(self.vocabulary)
        known = Counter(w for w in tokens if w in self.vocabulary)
        scores = {}
        for c in self.classes:
            denominator = self.token_total[c] + self.alpha * vocab_size
            score = math.log(self.doc_count[c] / n_docs)
            for word, n in known.items():
                score += n * math.log((self.word_count[c][word] + self.alpha) / denominator)
            scores[c] = score
        return scores

    def predict_proba(self, tokens: Sequence[str]) -> dict:
        """Posterior P(c | tokens) for every class, via a numerically stable softmax.

        exp() of a large negative log score underflows to 0.0, so subtract the
        maximum first (log-sum-exp trick): the ratios are unchanged and the best
        class gets exp(0) = 1.
        """
        scores = self.joint_log_likelihood(tokens)
        if not scores:
            return {}
        best = max(scores.values())
        exps = {c: math.exp(s - best) for c, s in scores.items()}
        total = sum(exps.values())
        return {c: e / total for c, e in exps.items()}

    def top_k(self, tokens: Sequence[str], k: int = 3) -> list[tuple]:
        """The k most probable classes, highest first; ties broken by label."""
        probs = self.predict_proba(tokens)
        return sorted(probs.items(), key=lambda item: (-item[1], str(item[0])))[:k]

    def state(self) -> dict:
        """Plain-dict snapshot of all counts (used by tests to compare models)."""
        return {
            "doc_count": dict(+self.doc_count),
            "word_count": {c: dict(+wc) for c, wc in self.word_count.items() if +wc},
            "token_total": dict(+self.token_total),
            "vocabulary": dict(+self.vocabulary),
        }
