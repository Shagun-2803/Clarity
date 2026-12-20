import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

from transactions.models import Category, Transaction


@pytest.fixture
def alice(db):
    return User.objects.create_user("alice", password="alice-pass-123")


@pytest.fixture
def bob(db):
    return User.objects.create_user("bob", password="bob-pass-123")


@pytest.fixture
def client_for():
    """client_for(user) -> an APIClient authenticated as that user."""
    def make(user):
        client = APIClient()
        client.force_authenticate(user)
        return client
    return make


@pytest.fixture
def alice_category(alice):
    return Category.objects.create(user=alice, name="Alice private therapy")


@pytest.fixture
def bob_transaction(bob):
    return Transaction.objects.create(user=bob, amount="12.50", transaction_type="EXPENSE",
                                      date="2026-01-05", description="Coffee")
