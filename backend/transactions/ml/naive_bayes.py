"""Multinomial Naive Bayes for transaction descriptions, written from scratch.

Only the standard library is used, so every step can be explained:

1. tokenize()   "TRADER JOE'S #552"  ->  ["trader", "joe"]  (+ INCOME/EXPENSE as a "kind")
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


class MultinomialNB:
    """Multinomial Naive Bayes with Laplace smoothing over hashable class labels.

    For a document d with word counts n_w and a class c:

        log P(c | d)  =  log P(c)  +  sum_w  n_w * log P(w | c)  -  log Z

        P(c)     = N_c / N                           (share of training docs)
        P(w | c) = (count(w, c) + alpha) / (tokens_c + alpha * |V|)

    where |V| is the vocabulary size (distinct words seen in training) and Z
    normalises the probabilities. Words never seen in training are ignored.

    Optionally each document also has one categorical "kind" (here INCOME or
    EXPENSE). It is a separate feature with its own smoothed likelihood

        P(kind | c) = (docs of c with that kind + alpha) / (N_c + alpha * K)

    (K = number of distinct kinds) added to the score once per document. It is
    deliberately NOT treated as a word: a word's probability is shared out over
    all tokens of the class, which would make the kind count for more in classes
    with short descriptions.
    """

    def __init__(self, alpha: float = 1.0):
        if alpha <= 0:
            raise ValueError("alpha must be > 0 (alpha = 0 lets one unseen word zero a class)")
        self.alpha = alpha
        self.doc_count: Counter = Counter()                    # N_c
        self.word_count: dict = defaultdict(Counter)           # count(w, c)
        self.token_total: Counter = Counter()                  # tokens_c
        self.vocabulary: Counter = Counter()                   # word -> total occurrences
        self.kind_count: dict = defaultdict(Counter)           # docs of c with each kind
        self.kinds: Counter = Counter()                        # kind -> number of docs

    # -- training ------------------------------------------------------------------

    @classmethod
    def fit(cls, examples: Iterable[tuple], alpha: float = 1.0):
        """examples: (tokens, label) or (tokens, label, kind) tuples."""
        model = cls(alpha)
        for example in examples:
            model.add(*example)
        return model

    def add(self, tokens: Sequence[str], label: Hashable, kind: Hashable = None) -> None:
        """Learn one more example (also used when a user corrects a category)."""
        counts = Counter(tokens)
        self.doc_count[label] += 1
        self.word_count[label].update(counts)
        self.token_total[label] += len(tokens)
        self.vocabulary.update(counts)
        if kind is not None:
            self.kind_count[label][kind] += 1
            self.kinds[kind] += 1

    def remove(self, tokens: Sequence[str], label: Hashable, kind: Hashable = None) -> None:
        """Forget one example. add() followed by remove() restores the exact state."""
        counts = Counter(tokens)
        if (self.doc_count[label] < 1
                or any(self.word_count[label][w] < n for w, n in counts.items())
                or (kind is not None and self.kind_count[label][kind] < 1)):
            raise ValueError(f"example was never added to class {label!r}")
        self.doc_count[label] -= 1
        self.word_count[label].subtract(counts)
        self.token_total[label] -= len(tokens)
        self.vocabulary.subtract(counts)
        if kind is not None:
            self.kind_count[label][kind] -= 1
            self.kinds[kind] -= 1
        # Drop zero entries so the vocabulary size, kinds and class list stay correct.
        self.word_count[label] = +self.word_count[label]
        self.kind_count[label] = +self.kind_count[label]
        self.vocabulary = +self.vocabulary
        self.kinds = +self.kinds
        if self.doc_count[label] == 0:
            del self.doc_count[label], self.word_count[label], self.token_total[label]
            del self.kind_count[label]

    # -- prediction ----------------------------------------------------------------

    @property
    def classes(self) -> list:
        return [c for c, n in self.doc_count.items() if n > 0]

    def joint_log_likelihood(self, tokens: Sequence[str], kind: Hashable = None) -> dict:
        """log P(c) + sum_w n_w log P(w|c) [+ log P(kind|c)] per class, not normalised."""
        n_docs = sum(self.doc_count.values())
        vocab_size = len(self.vocabulary)
        known = Counter(w for w in tokens if w in self.vocabulary)
        scores = {}
        for c in self.classes:
            denominator = self.token_total[c] + self.alpha * vocab_size
            score = math.log(self.doc_count[c] / n_docs)
            for word, n in known.items():
                score += n * math.log((self.word_count[c][word] + self.alpha) / denominator)
            if kind is not None and kind in self.kinds:   # an unseen kind tells us nothing
                score += math.log((self.kind_count[c][kind] + self.alpha)
                                  / (self.doc_count[c] + self.alpha * len(self.kinds)))
            scores[c] = score
        return scores

    def predict_proba(self, tokens: Sequence[str], kind: Hashable = None) -> dict:
        """Posterior P(c | tokens) for every class, via a numerically stable softmax.

        exp() of a large negative log score underflows to 0.0, so subtract the
        maximum first (log-sum-exp trick): the ratios are unchanged and the best
        class gets exp(0) = 1.
        """
        scores = self.joint_log_likelihood(tokens, kind)
        if not scores:
            return {}
        best = max(scores.values())
        exps = {c: math.exp(s - best) for c, s in scores.items()}
        total = sum(exps.values())
        return {c: e / total for c, e in exps.items()}

    def top_k(self, tokens: Sequence[str], k: int = 3, kind: Hashable = None) -> list[tuple]:
        """The k most probable classes, highest first; ties broken by label."""
        probs = self.predict_proba(tokens, kind)
        return sorted(probs.items(), key=lambda item: (-item[1], str(item[0])))[:k]

    def state(self) -> dict:
        """Plain-dict snapshot of all counts (used by tests to compare models)."""
        return {
            "doc_count": dict(+self.doc_count),
            "word_count": {c: dict(+wc) for c, wc in self.word_count.items() if +wc},
            "token_total": dict(+self.token_total),
            "vocabulary": dict(+self.vocabulary),
            "kind_count": {c: dict(+kc) for c, kc in self.kind_count.items() if +kc},
            "kinds": dict(+self.kinds),
        }
