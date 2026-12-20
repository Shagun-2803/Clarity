"""POST /api/transactions/suggest-category/ : per-user Naive Bayes suggestions."""
import pytest
from rest_framework.test import APIClient

from transactions.models import Category, Transaction

URL = "/api/transactions/suggest-category/"


def add(user, category, description, tx_type="EXPENSE", n=1):
    for _ in range(n):
        Transaction.objects.create(user=user, category=category, amount="10.00",
                                   transaction_type=tx_type, date="2026-03-01",
                                   description=description)


@pytest.fixture
def alice_history(alice):
    dining = Category.objects.create(user=alice, name="Dining")
    groceries = Category.objects.create(user=alice, name="Groceries")
    transport = Category.objects.create(user=alice, name="Transport")
    salary = Category.objects.create(user=alice, name="Salary")
    add(alice, dining, "STARBUCKS STORE #123", n=3)
    add(alice, dining, "Uber Eats order", n=2)
    add(alice, groceries, "TRADER JOE'S", n=3)
    add(alice, transport, "UBER TRIP", n=3)
    add(alice, salary, "ACME CORP PAYROLL", tx_type="INCOME", n=2)
    add(alice, None, "uncategorised starbucks")  # no label: must be ignored for training
    return {"dining": dining, "groceries": groceries, "transport": transport, "salary": salary}


@pytest.mark.django_db
def test_requires_authentication():
    assert APIClient().post(URL, {"description": "x"}, format="json").status_code == 401


@pytest.mark.django_db
def test_returns_top_three_with_probabilities(alice, alice_history, client_for):
    response = client_for(alice).post(URL, {"description": "Starbucks Store"}, format="json")
    assert response.status_code == 200
    body = response.json()
    suggestions = body["suggestions"]
    assert len(suggestions) == 3
    assert suggestions[0]["category"] == alice_history["dining"].id
    assert suggestions[0]["category_name"] == "Dining"
    probs = [s["probability"] for s in suggestions]
    assert probs == sorted(probs, reverse=True)
    assert all(0 <= p <= 1 for p in probs) and sum(probs) <= 1.0001
    assert body["trained_on"] == 13  # categorised transactions only


@pytest.mark.django_db
def test_context_words_beat_the_brand(alice, alice_history, client_for):
    api = client_for(alice)
    eats = api.post(URL, {"description": "UBER EATS"}, format="json").json()["suggestions"]
    trip = api.post(URL, {"description": "Uber trip downtown"}, format="json").json()["suggestions"]
    assert eats[0]["category_name"] == "Dining"
    assert trip[0]["category_name"] == "Transport"


@pytest.mark.django_db
def test_transaction_type_is_used(alice, alice_history, client_for):
    response = client_for(alice).post(URL, {"description": "monthly transfer",
                                            "transaction_type": "INCOME"}, format="json")
    assert response.json()["suggestions"][0]["category_name"] == "Salary"


@pytest.mark.django_db
def test_model_is_per_user(alice, alice_history, bob, client_for):
    bob_food = Category.objects.create(user=bob, name="Bob coffee")
    add(bob, bob_food, "STARBUCKS", n=10)
    alice_ids = {c.id for c in alice_history.values()}
    alice_s = client_for(alice).post(URL, {"description": "starbucks"}, format="json").json()
    assert {s["category"] for s in alice_s["suggestions"]} <= alice_ids
    bob_s = client_for(bob).post(URL, {"description": "starbucks"}, format="json").json()
    assert [s["category_name"] for s in bob_s["suggestions"]] == ["Bob coffee"]
    assert bob_s["trained_on"] == 10


@pytest.mark.django_db
def test_no_history_means_no_suggestions(bob, client_for):
    response = client_for(bob).post(URL, {"description": "starbucks"}, format="json")
    assert response.status_code == 200
    assert response.json() == {"suggestions": [], "trained_on": 0}


@pytest.mark.django_db
def test_correcting_a_category_updates_the_next_suggestion(alice, alice_history, client_for):
    """The user re-labels 'Amazon Fresh' from Shopping to Groceries; suggestions follow."""
    api = client_for(alice)
    shopping = Category.objects.create(user=alice, name="Shopping")
    add(alice, shopping, "AMAZON FRESH order", n=2)
    first = api.post(URL, {"description": "Amazon Fresh order"}, format="json").json()
    assert first["suggestions"][0]["category_name"] == "Shopping"

    for tx in Transaction.objects.filter(description="AMAZON FRESH order"):
        assert api.patch(f"/api/transactions/{tx.id}/",
                         {"category": alice_history["groceries"].id},
                         format="json").status_code == 200

    after = api.post(URL, {"description": "Amazon Fresh order"}, format="json").json()
    assert after["suggestions"][0]["category_name"] == "Groceries"


@pytest.mark.django_db
@pytest.mark.parametrize("payload,field", [
    ({}, "description"),
    ({"description": "   "}, "description"),
    ({"description": "x" * 501}, "description"),
    ({"description": "coffee", "transaction_type": "REFUND"}, "transaction_type"),
])
def test_validation(alice, client_for, payload, field):
    response = client_for(alice).post(URL, payload, format="json")
    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.django_db
def test_does_not_shadow_transaction_detail_routes(alice, client_for):
    """'suggest-category' must not be read as a transaction id (it was a 405 before)."""
    assert client_for(alice).get(URL).status_code == 405  # POST only
