"""A user must never be able to read or attach another user's data."""
import pytest

TX = {"amount": "5.00", "transaction_type": "EXPENSE", "date": "2026-01-01", "description": "x"}


@pytest.mark.django_db
def test_cannot_create_transaction_with_someone_elses_category(bob, alice_category, client_for):
    response = client_for(bob).post("/api/transactions/", {**TX, "category": alice_category.id},
                                    format="json")
    assert response.status_code == 400
    assert "category" in response.json()
    # And the other user's category name must not appear anywhere in the response.
    assert alice_category.name not in response.content.decode()


@pytest.mark.django_db
def test_cannot_move_own_transaction_into_someone_elses_category(bob, bob_transaction,
                                                                alice_category, client_for):
    response = client_for(bob).patch(f"/api/transactions/{bob_transaction.id}/",
                                     {"category": alice_category.id}, format="json")
    assert response.status_code == 400
    bob_transaction.refresh_from_db()
    assert bob_transaction.category is None


@pytest.mark.django_db
def test_can_use_own_category(alice, alice_category, client_for):
    response = client_for(alice).post("/api/transactions/", {**TX, "category": alice_category.id},
                                      format="json")
    assert response.status_code == 201
    assert response.json()["category_name"] == alice_category.name


@pytest.mark.django_db
def test_category_is_optional(alice, client_for):
    response = client_for(alice).post("/api/transactions/", {**TX, "category": None}, format="json")
    assert response.status_code == 201
