"""Per-user data isolation: bob must not be able to see, change or even detect alice's data.

Objects that belong to someone else must behave exactly like objects that do not
exist (404 / "invalid choice"), so ids cannot be probed.
"""
import pytest

from transactions.models import Category, Transaction

TX_URL = "/api/transactions/"
CAT_URL = "/api/categories/"
MISSING_ID = 999999


@pytest.fixture
def alice_tx(alice, alice_category):
    return Transaction.objects.create(user=alice, amount="80.00", transaction_type="EXPENSE",
                                      date="2026-02-02", description="Alice therapy session",
                                      category=alice_category)


@pytest.fixture
def as_bob(bob, client_for):
    return client_for(bob)


@pytest.mark.django_db
def test_list_shows_only_own_transactions(as_bob, alice_tx, bob_transaction):
    ids = [t["id"] for t in as_bob.get(TX_URL).json()]
    assert ids == [bob_transaction.id]


@pytest.mark.django_db
def test_list_shows_only_own_categories(as_bob, bob, alice_category):
    Category.objects.create(user=bob, name="Bob food")
    assert [c["name"] for c in as_bob.get(CAT_URL).json()] == ["Bob food"]


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_foreign_transaction_is_indistinguishable_from_missing(as_bob, alice_tx, method):
    payload = {"amount": "1.00", "transaction_type": "EXPENSE", "date": "2026-01-01"}
    call = getattr(as_bob, method)
    foreign = call(f"{TX_URL}{alice_tx.id}/", payload, format="json")
    missing = call(f"{TX_URL}{MISSING_ID}/", payload, format="json")
    assert foreign.status_code == missing.status_code == 404
    assert foreign.json() == missing.json()
    alice_tx.refresh_from_db()
    assert alice_tx.amount == 80 and alice_tx.description == "Alice therapy session"


@pytest.mark.django_db
@pytest.mark.parametrize("method", ["get", "patch", "delete"])
def test_foreign_category_is_indistinguishable_from_missing(as_bob, alice_category, method):
    call = getattr(as_bob, method)
    foreign = call(f"{CAT_URL}{alice_category.id}/", {"name": "pwned"}, format="json")
    missing = call(f"{CAT_URL}{MISSING_ID}/", {"name": "pwned"}, format="json")
    assert foreign.status_code == missing.status_code == 404
    alice_category.refresh_from_db()
    assert alice_category.name == "Alice private therapy"


@pytest.mark.django_db
def test_filtering_by_foreign_category_leaks_nothing(as_bob, alice_tx, alice_category):
    """?category=<alice's id> must look exactly like ?category=<id that does not exist>.

    Otherwise the different status codes (200 [] vs 400) tell bob which ids exist.
    """
    foreign = as_bob.get(TX_URL, {"category": alice_category.id})
    missing = as_bob.get(TX_URL, {"category": MISSING_ID})
    assert foreign.status_code == missing.status_code
    assert "Alice" not in foreign.content.decode()


@pytest.mark.django_db
def test_cannot_create_category_for_another_user(as_bob, bob, alice):
    response = as_bob.post(CAT_URL, {"name": "Sneaky", "user": alice.id}, format="json")
    assert response.status_code == 201
    assert Category.objects.get(id=response.json()["id"]).user == bob


@pytest.mark.django_db
def test_jwt_of_one_user_only_sees_that_user(alice, bob, alice_tx, bob_transaction):
    """End to end with real tokens rather than force_authenticate."""
    from rest_framework.test import APIClient
    client = APIClient()
    token = client.post("/api/auth/login/", {"username": "bob", "password": "bob-pass-123"},
                        format="json").json()["access"]
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert [t["id"] for t in client.get(TX_URL).json()] == [bob_transaction.id]
    assert client.get(f"{TX_URL}{alice_tx.id}/").status_code == 404
