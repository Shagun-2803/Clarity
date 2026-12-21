"""evaluate_recurring runs, and production settings match what the dev protocol selects."""
from io import StringIO

from django.core.management import call_command


def test_production_settings_match_dev_selection():
    out = StringIO()
    call_command("evaluate_recurring", stdout=out)
    assert "(matches)" in out.getvalue(), "update RECURRING_* in transactions/dashboard.py"
