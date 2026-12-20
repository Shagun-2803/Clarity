"""GET /api/dashboard/forecast/ and GET /api/dashboard/anomalies/."""
from datetime import date
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient

from transactions import dashboard
from transactions.demo_data import ANOMALIES
from transactions.models import Category, Transaction

FORECAST = "/api/dashboard/forecast/"
ANOMALY = "/api/dashboard/anomalies/"
TODAY = date(2026, 12, 20)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dashboard, "today", lambda: TODAY)


@pytest.fixture
def demo(db):
    call_command("seed_demo", "--end-date", TODAY.isoformat(), "--password", "demo-pass-2026",
                 stdout=StringIO())
    return User.objects.get(username="demo")


def by_name(body):
    return {c["category_name"]: c for c in body["categories"]}


# --- forecast -----------------------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("url", [FORECAST, ANOMALY])
def test_requires_authentication(url):
    assert APIClient().get(url).status_code == 401


@pytest.mark.django_db
def test_forecast_months_and_shape(demo, client_for):
    body = client_for(demo).get(FORECAST).json()
    assert body["month"] == "2026-12"
    # Data starts 2026-06-21 (partial month, excluded); December is in progress.
    assert body["history_months"] == ["2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
    for c in body["categories"]:
        assert len(c["history"]) == 5
        assert c["method"] == "holt"
        assert c["forecast"] >= 0


@pytest.mark.django_db
def test_forecast_of_a_fixed_bill_is_that_bill(demo, client_for):
    rent = by_name(client_for(demo).get(FORECAST).json())["Rent"]
    assert rent["history"] == [1850.0] * 5
    assert rent["forecast"] == pytest.approx(1850.0)
    assert rent["spent_so_far"] == pytest.approx(1850.0)  # paid on 1 December


@pytest.mark.django_db
def test_forecast_excludes_income_and_totals_add_up(demo, client_for):
    body = client_for(demo).get(FORECAST).json()
    names = set(by_name(body))
    assert "Salary" not in names and "Freelance" not in names
    assert body["total"]["forecast"] == pytest.approx(
        sum(c["forecast"] for c in body["categories"]), abs=0.05)
    assert body["total"]["history"] == pytest.approx(
        [sum(c["history"][i] for c in body["categories"]) for i in range(5)], abs=0.05)


@pytest.mark.django_db
def test_forecast_reports_backtest_against_last_month(demo, client_for):
    backtest = client_for(demo).get(FORECAST).json()["backtest"]
    assert backtest["points"] > 0
    assert backtest["mae_holt"] >= 0 and backtest["mae_last_month"] >= 0
    assert set(backtest) >= {"points", "mae_holt", "mae_last_month"}


@pytest.mark.django_db
def test_forecast_is_per_user(demo, bob, client_for):
    Transaction.objects.create(user=bob, amount="9999.00", transaction_type="EXPENSE",
                               date="2026-11-05", description="Bob yacht")
    names = set(by_name(client_for(demo).get(FORECAST).json()))
    assert "Uncategorised" not in names
    bob_body = client_for(bob).get(FORECAST).json()
    assert [c["category_name"] for c in bob_body["categories"]] == ["Uncategorised"]
    # Bob's only month is his first (partial) month -> no complete history.
    assert bob_body["categories"][0]["method"] == "insufficient_data"


@pytest.mark.django_db
def test_forecast_with_no_data(bob, client_for):
    body = client_for(bob).get(FORECAST).json()
    assert body["categories"] == []
    assert body["total"]["forecast"] is None
    assert body["backtest"]["points"] == 0


# --- anomalies ------------------------------------------------------------------------

@pytest.mark.django_db
def test_known_anomalies_are_flagged(demo, client_for):
    body = client_for(demo).get(ANOMALY).json()
    flagged = {a["description"] for a in body["anomalies"]}
    for known in ANOMALIES:
        assert known.description in flagged
    first = body["anomalies"][0]
    assert set(first) >= {"id", "date", "description", "category_name", "amount", "median",
                          "z", "direction", "method"}
    dates = [a["date"] for a in body["anomalies"]]
    assert dates == sorted(dates, reverse=True)


@pytest.mark.django_db
def test_anomalies_skip_small_categories_and_ignore_income(alice, client_for):
    travel = Category.objects.create(user=alice, name="Travel")
    for amount in ["100.00", "120.00", "4000.00"]:
        Transaction.objects.create(user=alice, category=travel, amount=amount,
                                   transaction_type="EXPENSE", date="2026-11-01")
    for amount in ["10.00"] * 9 + ["5000.00"]:
        Transaction.objects.create(user=alice, amount=amount, transaction_type="INCOME",
                                   date="2026-11-02")
    body = client_for(alice).get(ANOMALY).json()
    assert body["anomalies"] == []
    assert body["skipped"] == [{"category_name": "Travel", "count": 3}]
    assert body["min_count"] == 8 and body["threshold"] == dashboard.ANOMALY_THRESHOLD


@pytest.mark.django_db
def test_anomalies_are_per_user(demo, bob, client_for):
    bob_body = client_for(bob).get(ANOMALY).json()
    assert bob_body["anomalies"] == []
    ids = {a["id"] for a in client_for(demo).get(ANOMALY).json()["anomalies"]}
    assert Transaction.objects.filter(id__in=ids).exclude(user=demo).count() == 0
