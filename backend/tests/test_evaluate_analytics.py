"""evaluate_analytics runs, and production settings match what the dev protocol selects."""
from io import StringIO

from django.core.management import call_command


def test_production_settings_match_dev_selection():
    out = StringIO()
    call_command("evaluate_analytics", stdout=out)
    text = out.getvalue()
    assert text.count("(matches)") == 2, "update FORECAST_*/ANOMALY_* in transactions/dashboard.py"
