"""The models and the committed migrations must agree.

If they drift, `makemigrations` creates new migration files at deploy time
(the old Docker entrypoint did exactly that), so different environments end up
with different, unreviewed schemas.
"""
from io import StringIO

import pytest
from django.core.management import call_command


@pytest.mark.django_db
def test_no_missing_migrations():
    out = StringIO()
    try:
        call_command("makemigrations", "--check", "--dry-run", stdout=out, stderr=out)
    except SystemExit:  # --check exits with status 1 when changes are pending
        pytest.fail(f"Models have changes without a migration:\n{out.getvalue()}")
