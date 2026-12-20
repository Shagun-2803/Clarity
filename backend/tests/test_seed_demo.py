"""The seed_demo management command: writes demo_data.generate() for one demo user."""
from datetime import date
from io import StringIO

import pytest
from django.contrib.auth.models import User
from django.core.management import CommandError, call_command
from rest_framework.test import APIClient

from transactions.demo_data import CATEGORIES, generate
from transactions.models import Category, Transaction

ARGS = ["--end-date", "2026-12-20", "--seed", "42", "--password", "demo-pass-2026"]


def seed(*extra):
    out = StringIO()
    call_command("seed_demo", *ARGS, *extra, stdout=out)
    return out.getvalue()


@pytest.mark.django_db
def test_creates_demo_user_who_can_log_in():
    seed()
    response = APIClient().post("/api/auth/login/", {"username": "demo",
                                                    "password": "demo-pass-2026"}, format="json")
    assert response.status_code == 200


@pytest.mark.django_db
def test_writes_exactly_the_generated_data():
    output = seed()
    expected = generate(end=date(2026, 12, 20), months=6, seed=42)
    demo = User.objects.get(username="demo")
    rows = sorted((t.date, t.amount, t.transaction_type, t.category.name, t.description)
                  for t in Transaction.objects.filter(user=demo).select_related("category"))
    assert rows == sorted((e.date, e.amount, e.transaction_type, e.category, e.description)
                          for e in expected)
    assert str(len(expected)) in output


@pytest.mark.django_db
def test_creates_each_category_once_for_the_demo_user():
    seed()
    demo = User.objects.get(username="demo")
    names = list(Category.objects.filter(user=demo).values_list("name", flat=True))
    assert sorted(names) == sorted(CATEGORIES)
    assert Category.objects.exclude(user=demo).count() == 0


@pytest.mark.django_db
def test_running_twice_resets_instead_of_duplicating():
    seed()
    first = Transaction.objects.count()
    seed()
    assert Transaction.objects.count() == first
    assert Category.objects.count() == len(CATEGORIES)


@pytest.mark.django_db
def test_other_users_are_untouched(alice, bob_transaction):
    Category.objects.create(user=alice, name="Alice private therapy")
    seed()
    seed()
    assert Transaction.objects.filter(user__username="bob").count() == 1
    assert Category.objects.filter(user=alice).count() == 1


@pytest.mark.django_db
def test_custom_username_and_months():
    seed("--username", "demo2", "--months", "3")
    assert Transaction.objects.filter(user__username="demo2").count() == \
        len(generate(end=date(2026, 12, 20), months=3, seed=42))


@pytest.mark.django_db
def test_refuses_to_overwrite_a_staff_account():
    User.objects.create_superuser("admin", password="x-admin-pass-123")
    with pytest.raises(CommandError, match="staff"):
        seed("--username", "admin")


@pytest.mark.django_db
def test_rejects_bad_end_date():
    with pytest.raises(CommandError):
        call_command("seed_demo", "--end-date", "20-12-2026", stdout=StringIO())
