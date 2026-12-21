"""Database glue for the analytics endpoints (forecast, anomalies, recurring payments).

The maths lives in transactions/analytics/ (pure, unit-tested). This module only
loads the requesting user's expense rows and shapes the JSON. Everything is
computed per request from the current data, so edits are reflected immediately.
"""
from collections import Counter

from django.utils import timezone

from .analytics.anomalies import MIN_COUNT, THRESHOLD, find_anomalies
from .analytics.forecast import backtest, forecast_next, mae
from .analytics.monthly import month_key, monthly_series
from .analytics.recurring import find_recurring
from .models import Category, Transaction

UNCATEGORISED = "Uncategorised"
# Settings chosen on dev seeds by `manage.py evaluate_analytics` (see docs/forecast-and-anomalies.md).
FORECAST_ALPHA = 0.1    # fixed pair beat per-series fitting (which overfits short series)
FORECAST_BETA = 0.05
BACKTEST_MIN_TRAIN = 3
ANOMALY_LOG_SCALE = True
ANOMALY_THRESHOLD = 5.0   # best F1 on dev seeds (the textbook 3.5 flags too much here)
RECURRING_MIN_OCCURRENCES = 3   # chosen on dev seeds by `manage.py evaluate_recurring`
RECURRING_MIN_SHARE = 0.7       # (see docs/recurring-payments.md)


def today():
    """The user's 'now'; a function so tests can freeze it."""
    return timezone.localdate()


def _round(value):
    return None if value is None else round(value, 2)


def _summarise(points):
    if not points:
        return {"points": 0, "mae_holt": None, "mae_last_month": None}
    actual = [p["actual"] for p in points]
    return {
        "points": len(points),
        "mae_holt": _round(mae(actual, [p["holt"] for p in points])),
        "mae_last_month": _round(mae(actual, [p["last_month"] for p in points])),
    }


def _category_names(user):
    names = dict(Category.objects.filter(user=user).values_list("id", "name"))
    return lambda category_id: names.get(category_id, UNCATEGORISED)


def forecast_for_user(user):
    rows = (Transaction.objects.filter(user=user, transaction_type="EXPENSE")
            .values_list("date", "category_id", "amount"))
    data = monthly_series(rows, today())
    name = _category_names(user)

    categories, all_points = [], []
    for category_id, history in data["series"].items():
        prediction = forecast_next(history, FORECAST_ALPHA, FORECAST_BETA)
        points = backtest(history, BACKTEST_MIN_TRAIN, FORECAST_ALPHA, FORECAST_BETA)
        all_points += points
        categories.append({
            "category": category_id,
            "category_name": name(category_id),
            "history": history,
            "forecast": _round(prediction["value"]),
            "method": prediction["method"],
            "alpha": prediction["alpha"],
            "beta": prediction["beta"],
            "spent_so_far": _round(data["so_far"].get(category_id, 0.0)),
            "backtest": _summarise(points),
        })
    categories.sort(key=lambda c: (-(c["forecast"] or 0), c["category_name"]))

    forecasts = [c["forecast"] for c in categories if c["forecast"] is not None]
    history_columns = zip(*(c["history"] for c in categories)) if categories else []
    return {
        "month": month_key(data["current"]),
        "history_months": [month_key(m) for m in data["months"]],
        "categories": categories,
        "total": {
            "history": [_round(sum(column)) for column in history_columns],
            "forecast": _round(sum(forecasts)) if forecasts else None,
            "spent_so_far": _round(sum(data["so_far"].values())),
        },
        "backtest": _summarise(all_points),
    }


def anomalies_for_user(user):
    expenses = list(Transaction.objects.filter(user=user, transaction_type="EXPENSE")
                    .select_related("category"))
    result = find_anomalies(expenses, value=lambda t: t.amount, group=lambda t: t.category_id,
                            threshold=ANOMALY_THRESHOLD, min_count=MIN_COUNT, log=ANOMALY_LOG_SCALE)
    name = _category_names(user)
    anomalies = [{
        "id": a["item"].id,
        "date": a["item"].date.isoformat(),
        "description": a["item"].description,
        "category": a["item"].category_id,
        "category_name": name(a["item"].category_id),
        "amount": _round(float(a["item"].amount)),
        "median": _round(a["median"]),
        "z": round(a["z"], 2),
        "direction": a["direction"],
        "method": a["method"],
    } for a in result["anomalies"]]
    anomalies.sort(key=lambda a: (a["date"], abs(a["z"])), reverse=True)
    skipped = sorted(({"category_name": name(k), "count": n} for k, n in result["skipped"].items()),
                     key=lambda s: s["category_name"])
    return {"anomalies": anomalies, "skipped": skipped, "threshold": ANOMALY_THRESHOLD,
            "min_count": MIN_COUNT, "log_scale": ANOMALY_LOG_SCALE}


def recurring_for_user(user):
    """Recurring payments (subscriptions, bills, salary) found in the user's history."""
    rows = list(Transaction.objects.filter(user=user).select_related("category"))
    found = find_recurring(rows, date=lambda t: t.date, description=lambda t: t.description,
                           amount=lambda t: t.amount, kind=lambda t: t.transaction_type,
                           today=today(), min_occurrences=RECURRING_MIN_OCCURRENCES,
                           min_share=RECURRING_MIN_SHARE)
    series = []
    for s in found:
        counts = Counter(t.category_id for t in s["items"] if t.category_id is not None)
        category = counts.most_common(1)[0][0] if counts else None
        series.append({
            "name": s["name"],
            "transaction_type": s["kind"],
            "category": category,
            "category_name": next((t.category.name for t in s["items"]
                                   if t.category_id == category), None) if category else None,
            "period": s["period"],
            "median_gap_days": s["median_gap"],
            "share_on_schedule": s["share_on_schedule"],
            "occurrences": s["occurrences"],
            "first_date": s["first_date"].isoformat(),
            "last_date": s["last_date"].isoformat(),
            "amount": _round(s["amount"]),
            "monthly_cost": _round(s["monthly_cost"]),
            "next_expected": s["next_expected"].isoformat(),
            "status": s["status"],
            "transactions": [{"id": t.id, "date": t.date.isoformat(), "amount": _round(float(t.amount))}
                             for t in s["items"]],
        })

    def total(kind):
        return _round(sum(s["monthly_cost"] for s in found if s["kind"] == kind))

    return {"series": series,
            "monthly_total": {"expense": total("EXPENSE"), "income": total("INCOME")}}
