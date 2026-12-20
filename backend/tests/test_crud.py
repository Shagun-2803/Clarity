"""Create / read / update / delete, filtering and ordering for transactions and categories."""
from decimal import Decimal

import pytest

from transactions.models import Category, Transaction

TX_URL = "/api/transactions/"
CAT_URL = "/api/categories/"


@pytest.fixture
def api(alice, client_for):
    return client_for(alice)


@pytest.fixture
def groceries(alice):
    return Category.objects.create(user=alice, name="Groceries")


def make_tx(user, **kw):
    defaults = dict(amount="10.00", transaction_type="EXPENSE", date="2026-03-01", description="x")
    defaults.update(kw)
    return Transaction.objects.create(user=user, **defaults)


# --- transactions -------------------------------------------------------------

@pytest.mark.django_db
def test_create_transaction(api, alice, groceries):
    response = api.post(TX_URL, {"amount": "23.45", "transaction_type": "EXPENSE",
                                 "date": "2026-03-02", "description": "Trader Joe's",
                                 "category": groceries.id}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["amount"] == "23.45"
    assert body["category_name"] == "Groceries"
    tx = Transaction.objects.get(id=body["id"])
    assert tx.user == alice  # owner comes from the token, never from the request body
    assert tx.amount == Decimal("23.45")


@pytest.mark.django_db
def test_create_ignores_user_field_in_body(api, alice, bob):
    response = api.post(TX_URL, {"amount": "1.00", "transaction_type": "INCOME",
                                 "date": "2026-03-02", "user": bob.id}, format="json")
    assert response.status_code == 201
    assert Transaction.objects.get(id=response.json()["id"]).user == alice


@pytest.mark.django_db
@pytest.mark.parametrize("field,value", [("transaction_type", "REFUND"), ("date", "yesterday"),
                                         ("amount", "abc"), ("amount", "123456789.00")])
def test_create_rejects_invalid_fields(api, field, value):
    data = {"amount": "5.00", "transaction_type": "EXPENSE", "date": "2026-03-02", field: value}
    response = api.post(TX_URL, data, format="json")
    assert response.status_code == 400
    assert field in response.json()


@pytest.mark.django_db
def test_list_is_newest_first(api, alice):
    make_tx(alice, date="2026-01-01", description="old")
    make_tx(alice, date="2026-03-01", description="new")
    make_tx(alice, date="2026-02-01", description="mid")
    response = api.get(TX_URL)
    assert response.status_code == 200
    assert [t["description"] for t in response.json()] == ["new", "mid", "old"]


@pytest.mark.django_db
def test_uncategorised_transaction_has_null_category_name(api, alice):
    """The response shape should not change depending on the data."""
    make_tx(alice)
    item = api.get(TX_URL).json()[0]
    assert "category_name" in item
    assert item["category_name"] is None


@pytest.mark.django_db
def test_retrieve(api, alice):
    tx = make_tx(alice, description="Rent")
    response = api.get(f"{TX_URL}{tx.id}/")
    assert response.status_code == 200
    assert response.json()["description"] == "Rent"


@pytest.mark.django_db
def test_put_replaces_transaction(api, alice, groceries):
    tx = make_tx(alice)
    response = api.put(f"{TX_URL}{tx.id}/", {"amount": "99.99", "transaction_type": "INCOME",
                                              "date": "2026-04-01", "description": "Refund",
                                              "category": groceries.id}, format="json")
    assert response.status_code == 200
    tx.refresh_from_db()
    assert (tx.amount, tx.transaction_type, tx.category) == (Decimal("99.99"), "INCOME", groceries)


@pytest.mark.django_db
def test_patch_updates_one_field(api, alice):
    tx = make_tx(alice, description="before")
    response = api.patch(f"{TX_URL}{tx.id}/", {"description": "after"}, format="json")
    assert response.status_code == 200
    tx.refresh_from_db()
    assert tx.description == "after" and tx.amount == Decimal("10.00")


@pytest.mark.django_db
def test_delete(api, alice):
    tx = make_tx(alice)
    assert api.delete(f"{TX_URL}{tx.id}/").status_code == 204
    assert not Transaction.objects.filter(id=tx.id).exists()


@pytest.mark.django_db
def test_filter_by_type_and_category(api, alice, groceries):
    make_tx(alice, transaction_type="INCOME", description="salary")
    make_tx(alice, category=groceries, description="food")
    make_tx(alice, description="other")
    incomes = api.get(TX_URL, {"transaction_type": "INCOME"}).json()
    assert [t["description"] for t in incomes] == ["salary"]
    food = api.get(TX_URL, {"category": groceries.id}).json()
    assert [t["description"] for t in food] == ["food"]


@pytest.mark.django_db
def test_ordering_by_amount(api, alice):
    for amount in ["30.00", "10.00", "20.00"]:
        make_tx(alice, amount=amount)
    amounts = [t["amount"] for t in api.get(TX_URL, {"ordering": "amount"}).json()]
    assert amounts == ["10.00", "20.00", "30.00"]
    amounts = [t["amount"] for t in api.get(TX_URL, {"ordering": "-amount"}).json()]
    assert amounts == ["30.00", "20.00", "10.00"]


# --- categories -----------------------------------------------------------------

@pytest.mark.django_db
def test_category_crud(api, alice):
    created = api.post(CAT_URL, {"name": "Travel"}, format="json")
    assert created.status_code == 201
    cat_id = created.json()["id"]
    assert Category.objects.get(id=cat_id).user == alice

    assert [c["name"] for c in api.get(CAT_URL).json()] == ["Travel"]
    assert api.patch(f"{CAT_URL}{cat_id}/", {"name": "Trips"}, format="json").status_code == 200
    assert Category.objects.get(id=cat_id).name == "Trips"
    assert api.delete(f"{CAT_URL}{cat_id}/").status_code == 204
    assert not Category.objects.filter(id=cat_id).exists()


@pytest.mark.django_db
def test_deleting_category_keeps_its_transactions(api, alice, groceries):
    tx = make_tx(alice, category=groceries)
    api.delete(f"{CAT_URL}{groceries.id}/")
    tx.refresh_from_db()
    assert tx.category is None  # on_delete=SET_NULL


@pytest.mark.django_db
def test_category_name_required(api):
    response = api.post(CAT_URL, {}, format="json")
    assert response.status_code == 400
    assert "name" in response.json()
