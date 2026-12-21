"""Recurring-series detection (pure, no database)."""
from datetime import date, timedelta

import pytest

from transactions.analytics.recurring import (
    cluster_keys, detect_period, find_recurring, merchant_key, next_expected,
)

TODAY = date(2026, 12, 21)


def tx(d, description, amount=10.0, kind="EXPENSE"):
    return {"date": d, "description": description, "amount": amount, "kind": kind}


def run(items, **kwargs):
    return find_recurring(items, date=lambda t: t["date"], description=lambda t: t["description"],
                          amount=lambda t: t["amount"], kind=lambda t: t["kind"],
                          today=kwargs.pop("today", TODAY), **kwargs)


def monthly(description, day, months, amount=10.0, start=(2026, 6)):
    year, month = start
    out = []
    for _ in range(months):
        out.append(tx(date(year, month, day), description, amount))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


# --- grouping ---------------------------------------------------------------------------

def test_merchant_key_drops_numbers_and_case():
    assert merchant_key("STARBUCKS STORE #1234") == ("starbucks", "store")
    assert merchant_key("Netflix.com 12/07") == ("netflix", "com")
    assert merchant_key("#5521") == ()


def test_cluster_keys_folds_suffixes_into_the_shortest_prefix():
    keys = [("starbucks", "store"), ("starbucks", "store", "oakland", "ca"),
            ("uber", "trip"), ("uber", "eats", "order")]
    roots = cluster_keys(keys)
    assert roots[("starbucks", "store", "oakland", "ca")] == ("starbucks", "store")
    # Different merchants that only share a first word stay apart.
    assert roots[("uber", "trip")] == ("uber", "trip")
    assert roots[("uber", "eats", "order")] == ("uber", "eats", "order")


# --- period detection -------------------------------------------------------------------

@pytest.mark.parametrize("gaps,period", [
    ([7, 7, 7, 7], "weekly"),
    ([14, 14, 13, 15], "biweekly"),
    ([31, 30, 31, 28, 31], "monthly"),
    ([365, 366], "yearly"),
])
def test_detect_period(gaps, period):
    assert detect_period(gaps)["period"] == period


def test_one_missed_week_is_tolerated():
    assert detect_period([7, 7, 14, 7, 7])["period"] == "weekly"


def test_median_near_30_but_erratic_is_rejected():
    # median gap is 30, but the gaps are all over the place: not a subscription.
    assert detect_period([20, 41, 30, 25, 37]) is None


def test_irregular_gaps_are_rejected():
    assert detect_period([5, 40, 12, 33, 20]) is None


def test_next_expected_keeps_day_of_month():
    assert next_expected(date(2026, 1, 31), "monthly") == date(2026, 2, 28)
    assert next_expected(date(2026, 12, 7), "monthly") == date(2027, 1, 7)
    assert next_expected(date(2026, 12, 15), "weekly") == date(2026, 12, 22)
    assert next_expected(date(2026, 12, 15), "biweekly") == date(2026, 12, 29)
    assert next_expected(date(2025, 3, 1), "yearly") == date(2026, 3, 1)


# --- find_recurring ---------------------------------------------------------------------

def test_monthly_subscription_with_noisy_descriptions():
    items = monthly("NETFLIX.COM", 7, 6, 15.49)
    items[2]["description"] = "NETFLIX.COM #4411 LOS GATOS CA"
    [series] = run(items)
    assert series["period"] == "monthly"
    assert series["name"] == "NETFLIX.COM"
    assert series["occurrences"] == 6
    assert series["last_date"] == date(2026, 11, 7)
    assert series["next_expected"] == date(2026, 12, 7)
    assert series["amount"] == pytest.approx(15.49)
    assert series["monthly_cost"] == pytest.approx(15.49)
    assert series["status"] == "overdue"  # due 7 Dec, nothing by 21 Dec


def test_status_active_when_next_charge_is_not_late():
    [series] = run(monthly("Spotify USA", 12, 7, 11.99))   # last 12 Dec
    assert series["status"] == "active"
    assert series["next_expected"] == date(2027, 1, 12)


def test_weekly_cost_is_scaled_to_a_month():
    start = date(2026, 9, 1)
    [series] = run([tx(start + timedelta(weeks=i), "Yoga class", 22.0) for i in range(10)])
    assert series["period"] == "weekly"
    assert series["monthly_cost"] == pytest.approx(22.0 * 365.25 / 12 / 7)


def test_location_suffixes_group_even_without_a_bare_description():
    # Every line has a city appended, a different one each time: still one merchant.
    cities = ["OAKLAND CA", "SAN FRANCISCO CA", "BERKELEY CA", "OAKLAND CA"]
    items = [dict(t, description=f"ACME CORP PAYROLL {city}")
             for t, city in zip(monthly("x", 25, 4), cities)]
    [series] = run(items)
    assert series["occurrences"] == 4 and series["key"] == "acme corp"


def test_too_few_occurrences_is_not_a_series():
    assert run(monthly("Gym", 3, 2)) == []


def test_same_day_duplicates_count_once():
    items = monthly("Gym", 3, 4)
    items.append(tx(date(2026, 7, 3), "Gym"))
    [series] = run(items)
    assert series["occurrences"] == 4


def test_income_and_expense_are_separate_series():
    items = monthly("Transfer", 1, 4) + [dict(t, kind="INCOME") for t in monthly("Transfer", 15, 4)]
    kinds = sorted(s["kind"] for s in run(items))
    assert kinds == ["EXPENSE", "INCOME"]


def test_typical_amount_follows_recent_price():
    items = monthly("Streaming", 7, 6, 9.99)
    for t in items[-3:]:
        t["amount"] = 12.99   # price rise
    [series] = run(items)
    assert series["amount"] == pytest.approx(12.99)


def test_random_shopping_is_not_recurring():
    days = [3, 9, 41, 47, 95, 101, 160]
    items = [tx(date(2026, 6, 1) + timedelta(days=d), "TARGET STORE") for d in days]
    assert run(items) == []
