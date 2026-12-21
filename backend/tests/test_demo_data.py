"""Unit tests for the pure demo-data generator (no database needed)."""
from collections import Counter
from datetime import date
from decimal import Decimal

import pytest

from transactions.demo_data import (
    ANOMALIES, CATEGORIES, INCOME_CATEGORIES, DemoTransaction, add_months, generate,
)

END = date(2026, 12, 20)


@pytest.fixture(scope="module")
def data():
    return generate(end=END, months=6, seed=42)


def test_add_months_clamps_to_month_end():
    assert add_months(date(2026, 3, 31), -1) == date(2026, 2, 28)
    assert add_months(date(2026, 12, 20), -6) == date(2026, 6, 20)
    assert add_months(date(2026, 1, 15), 13) == date(2027, 2, 15)


def test_same_seed_same_data(data):
    assert generate(end=END, months=6, seed=42) == data


def test_different_seed_different_data(data):
    assert generate(end=END, months=6, seed=7) != data


def test_returns_sorted_demo_transactions(data):
    assert all(isinstance(t, DemoTransaction) for t in data)
    assert [t.date for t in data] == sorted(t.date for t in data)


def test_dates_cover_about_six_months(data):
    start = add_months(END, -6)
    assert all(start < t.date <= END for t in data)
    assert min(t.date for t in data) <= date(2026, 6, 30)


def test_realistic_volume(data):
    assert 200 <= len(data) <= 400


def test_amounts_are_positive_cents(data):
    for t in data:
        assert isinstance(t.amount, Decimal)
        assert t.amount > 0
        assert t.amount == t.amount.quantize(Decimal("0.01"))


def test_categories_and_types_are_consistent(data):
    for t in data:
        assert t.category in CATEGORIES
        expected = "INCOME" if t.category in INCOME_CATEGORIES else "EXPENSE"
        assert t.transaction_type == expected
        assert t.description.strip()


def test_every_full_month_has_rent_and_salary(data):
    for month in range(7, 12):  # July..November 2026 are fully inside the range
        in_month = [t for t in data if (t.date.year, t.date.month) == (2026, month)]
        assert Counter(t.category for t in in_month if t.category in ("Rent", "Salary")) == \
            {"Rent": 1, "Salary": 1}


def test_weekly_class_is_exactly_seven_days_apart(data):
    dates = [t.date for t in data if t.description == "CorePower Yoga weekly class"]
    assert len(dates) >= 24
    assert {(b - a).days for a, b in zip(dates, dates[1:])} == {7}


def test_monthly_subscription_has_fixed_price(data):
    netflix = [t for t in data if t.description == "NETFLIX.COM"]
    assert len(netflix) == 6
    assert {t.amount for t in netflix} == {Decimal("15.49")}


def test_known_anomalies_are_included(data):
    descriptions = {t.description for t in data}
    for anomaly in ANOMALIES:
        assert anomaly.description in descriptions


def test_every_category_is_used(data):
    used = {t.category for t in data}
    assert used == set(CATEGORIES)


def test_months_parameter_scales_volume():
    three = generate(end=END, months=3, seed=42)
    six = generate(end=END, months=6, seed=42)
    assert 0.35 < len(three) / len(six) < 0.65
