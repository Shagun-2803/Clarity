"""Glue between the database and the pure Naive Bayes model.

Training happens per request from the user's own categorised transactions.
That means:
  * the model is always per user (it only ever sees request.user's rows);
  * a corrected category (PATCH /api/transactions/<id>/) is used by the very
    next suggestion, with no stored model that could drift out of sync;
  * cost is one indexed query plus tokenising N short strings, which is about
    a millisecond for a few hundred transactions (see docs/category-classifier.md).
"""
from .ml.naive_bayes import MultinomialNB, tokenize
from .models import Category, Transaction


# Laplace smoothing constant, chosen on dev seeds by `manage.py evaluate_classifier`.
ALPHA = 0.25


def train_for_user(user) -> tuple[MultinomialNB, int]:
    rows = (Transaction.objects
            .filter(user=user, category__isnull=False)
            .values_list("description", "transaction_type", "category_id"))
    model = MultinomialNB(alpha=ALPHA)
    count = 0
    for description, tx_type, category_id in rows.iterator():
        model.add(tokenize(description), category_id, kind=tx_type)
        count += 1
    return model, count


def suggest_categories(user, description: str, transaction_type: str | None = None, k: int = 3):
    model, trained_on = train_for_user(user)
    top = model.top_k(tokenize(description), k=k, kind=transaction_type)
    names = dict(Category.objects.filter(user=user, id__in=[c for c, _ in top])
                 .values_list("id", "name"))
    suggestions = [{"category": category_id, "category_name": names[category_id],
                    "probability": round(probability, 4)}
                   for category_id, probability in top]
    return {"suggestions": suggestions, "trained_on": trained_on}
