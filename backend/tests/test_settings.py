"""Settings must come from the environment, never from values committed to git.

Each case loads core.settings in a fresh Python process, because Django reads
settings once per process and we want to try several environments.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent

# The key that used to be hard-coded in settings.py. It is public (it is in the
# upstream git history), so it must never be what the app actually signs with.
LEAKED_KEY = "django-insecure-+2_v7esn1(l%_z1z#!#cq*f4h@0f&cd@^v!)&(vr*i6040537c"

PROBE = (
    "import json, core.settings as s; "
    "print(json.dumps({'key': s.SECRET_KEY, 'debug': s.DEBUG, 'hosts': s.ALLOWED_HOSTS, "
    "'cors': s.CORS_ALLOWED_ORIGINS, 'engine': s.DATABASES['default']['ENGINE'], "
    "'db_name': str(s.DATABASES['default']['NAME'])}))"
)


def load_settings(**env):
    """Import core.settings with exactly these variables set.

    Variables given as "" count as "set but empty", which also stops python-dotenv
    from filling them in from a developer's local .env file.
    """
    base = {k: v for k, v in os.environ.items() if k in ("PATH", "SYSTEMROOT", "PYTHONPATH")}
    # Blank out everything the settings read so a local .env cannot leak into the test.
    for name in ("SECRET_KEY", "DEBUG", "ALLOWED_HOSTS", "CORS_ALLOWED_ORIGINS", "USE_SQLITE",
                 "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_HOST", "DB_PORT"):
        base[name] = ""
    base.update(env)
    result = subprocess.run([sys.executable, "-c", PROBE], cwd=BACKEND_DIR, env=base,
                            capture_output=True, text=True)
    return result


def test_secret_key_is_read_from_environment():
    result = load_settings(SECRET_KEY="from-env-123", DEBUG="false")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["key"] == "from-env-123"


def test_debug_defaults_to_off():
    result = load_settings(SECRET_KEY="x")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["debug"] is False


def test_missing_secret_key_is_an_error_in_production():
    result = load_settings(DEBUG="false")
    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr


def test_dev_fallback_key_is_not_the_leaked_one():
    result = load_settings(DEBUG="true")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["key"] != LEAKED_KEY


def test_leaked_key_is_rejected_even_if_configured():
    result = load_settings(SECRET_KEY=LEAKED_KEY, DEBUG="true")
    assert result.returncode != 0
    assert "SECRET_KEY" in result.stderr


@pytest.mark.parametrize("value", ["true", "True", "1", "yes"])
def test_use_sqlite_switches_database(value):
    result = load_settings(SECRET_KEY="x", USE_SQLITE=value)
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["engine"] == "django.db.backends.sqlite3"
    assert data["db_name"].endswith("db.sqlite3")


def test_postgres_is_used_when_sqlite_is_off():
    result = load_settings(SECRET_KEY="x", DB_NAME="clarity_ci", DB_HOST="db")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["engine"] == "django.db.backends.postgresql"
    assert data["db_name"] == "clarity_ci"


def test_hosts_and_cors_come_from_comma_separated_env():
    result = load_settings(SECRET_KEY="x", ALLOWED_HOSTS="a.com, b.com",
                           CORS_ALLOWED_ORIGINS="http://a.com,http://b.com")
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert data["hosts"] == ["a.com", "b.com"]
    assert data["cors"] == ["http://a.com", "http://b.com"]
