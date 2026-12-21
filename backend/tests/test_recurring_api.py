"""GET /api/transactions/recurring/."""
from datetime import date
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import call_command
from rest_framework.test import APIClient

from transactions import dashboard
from transactions.demo_data import MONTHLY, WEEKLY_CLASS
from transactions.models import Category, Transaction

URL = "/api/transactions/recurring/"
TODAY = date(2026, 12, 20)


@pytest.fixture(autouse=True)
def fixed_today(monkeypatch):
    monkeypatch.setattr(dashboard, "today", lambda: TODAY)


@pytest.fixture
def demo(db):
    call_command("seed_demo", "--end-date", TODAY.isoformat(), "--password", "demo-pass-2026",
                 stdout=StringIO())
    return User.objects.get(username="demo")


@pytest.mark.django_db
def test_requires_authentication():
    assert APIClient().get(URL).status_code == 401


@pytest.mark.django_db
def test_finds_all_planted_recurring_payments(demo, client_for):
    body = client_for(demo).get(URL).json()
    names = {s["name"] for s in body["series"]}
    planted = {bill.description for bill in MONTHLY} | {WEEKLY_CLASS[0]}
    assert planted <= names
    # One known false positive on this seed: Costco visits 28, 62, 36, 27 days apart look
    # like "monthly with one skipped month" (see docs/recurring-payments.md).
    assert names - planted == {"Costco Wholesale"}


@pytest.mark.django_db
def test_series_fields(demo, client_for):
    series = {s["name"]: s for s in client_for(demo).get(URL).json()["series"]}
    netflix = series["NETFLIX.COM"]
    assert netflix["period"] == "monthly"
    assert netflix["transaction_type"] == "EXPENSE"
    assert netflix["category_name"] == "Subscriptions"
    assert netflix["amount"] == 15.49
    assert netflix["last_date"] == "2026-12-07"
    assert netflix["next_expected"] == "2027-01-07"
    assert netflix["status"] == "active"
    assert netflix["occurrences"] == 6
    yoga = series[WEEKLY_CLASS[0]]
    assert yoga["period"] == "weekly"
    assert yoga["monthly_cost"] == pytest.approx(22 * 365.25 / 12 / 7, abs=0.01)
    assert len(netflix["transactions"]) == 6
    assert set(netflix["transactions"][0]) == {"id", "date", "amount"}


@pytest.mark.django_db
def test_monthly_totals(demo, client_for):
    body = client_for(demo).get(URL).json()
    expenses = [s for s in body["series"] if s["transaction_type"] == "EXPENSE"]
    assert body["monthly_total"]["expense"] == pytest.approx(
        sum(s["monthly_cost"] for s in expenses), abs=0.05)
    assert body["monthly_total"]["income"] == pytest.approx(4200.0)


@pytest.mark.django_db
def test_is_per_user(demo, bob, client_for):
    for month in (8, 9, 10, 11):
        Transaction.objects.create(user=bob, amount="9.99", transaction_type="EXPENSE",
                                   date=f"2026-{month:02d}-05", description="Bob's VPN")
    demo_names = {s["name"] for s in client_for(demo).get(URL).json()["series"]}
    assert "Bob's VPN" not in demo_names
    bob_body = client_for(bob).get(URL).json()
    assert [s["name"] for s in bob_body["series"]] == ["Bob's VPN"]
    assert bob_body["series"][0]["category_name"] is None


@pytest.mark.django_db
def test_category_is_the_most_common_one(alice, client_for):
    gym = Category.objects.create(user=alice, name="Gym")
    other = Category.objects.create(user=alice, name="Misc")
    for i, month in enumerate((8, 9, 10, 11)):
        Transaction.objects.create(user=alice, amount="30.00", transaction_type="EXPENSE",
                                   category=other if i == 0 else gym,
                                   date=f"2026-{month:02d}-03", description="Gym membership")
    [series] = client_for(alice).get(URL).json()["series"]
    assert series["category"] == gym.id and series["category_name"] == "Gym"
