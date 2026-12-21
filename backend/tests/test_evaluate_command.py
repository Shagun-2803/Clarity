"""The evaluation command runs and production ALPHA matches what the dev protocol selects."""
from io import StringIO

from django.core.management import call_command


def test_production_alpha_matches_dev_selection():
    out = StringIO()
    call_command("evaluate_classifier", stdout=out)
    text = out.getvalue()
    assert "(matches)" in text, "suggestions.ALPHA differs from the alpha chosen on dev seeds"
    assert "## 2. Results on held-out test seeds 11-20" in text
