"""Input validation for transactions."""
import pytest

TX = {"amount": "5.00", "transaction_type": "EXPENSE", "date": "2026-01-01", "description": "x"}


@pytest.mark.django_db
@pytest.mark.parametrize("amount", ["0", "0.00", "-50", "-0.01"])
def test_amount_must_be_positive(alice, client_for, amount):
    response = client_for(alice).post("/api/transactions/", {**TX, "amount": amount}, format="json")
    assert response.status_code == 400
    assert "amount" in response.json()


@pytest.mark.django_db
def test_smallest_positive_amount_is_accepted(alice, client_for):
    response = client_for(alice).post("/api/transactions/", {**TX, "amount": "0.01"}, format="json")
    assert response.status_code == 201
