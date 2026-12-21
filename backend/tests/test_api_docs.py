"""OpenAPI schema (drf-spectacular) and the interactive docs pages."""
from io import StringIO

import pytest
from django.core.management import call_command
from rest_framework.test import APIClient

EXPECTED_PATHS = {
    "/api/auth/register/", "/api/auth/login/", "/api/auth/token/refresh/",
    "/api/transactions/", "/api/transactions/{id}/",
    "/api/transactions/suggest-category/", "/api/transactions/recurring/",
    "/api/categories/", "/api/categories/{id}/",
    "/api/dashboard/forecast/", "/api/dashboard/anomalies/",
}


@pytest.fixture
def schema(db):
    response = APIClient().get("/api/schema/", HTTP_ACCEPT="application/vnd.oai.openapi+json")
    assert response.status_code == 200
    return response.json()


def test_schema_is_public_and_lists_every_endpoint(schema):
    assert schema["openapi"].startswith("3.")
    assert EXPECTED_PATHS <= set(schema["paths"])


def test_schema_documents_jwt_bearer_auth(schema):
    schemes = schema["components"]["securitySchemes"]
    assert any(s.get("scheme") == "bearer" and s.get("bearerFormat") == "JWT"
               for s in schemes.values())


def test_custom_endpoints_have_documented_responses(schema):
    forecast = schema["paths"]["/api/dashboard/forecast/"]["get"]["responses"]["200"]
    ref = forecast["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
    assert {"month", "categories", "total", "backtest"} <= set(
        schema["components"]["schemas"][ref]["properties"])
    suggest = schema["paths"]["/api/transactions/suggest-category/"]["post"]
    assert "requestBody" in suggest


@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/api/docs/", "/api/redoc/"])
def test_docs_pages_render(url):
    response = APIClient().get(url)
    assert response.status_code == 200
    assert b"/api/schema/" in response.content


@pytest.mark.django_db
def test_schema_generates_without_warnings(tmp_path):
    # --fail-on-warn turns "could not guess the response type of this view" into an error.
    call_command("spectacular", "--validate", "--fail-on-warn",
                 "--file", str(tmp_path / "schema.yml"), stdout=StringIO(), stderr=StringIO())


# --- the documented shapes match what the endpoints really return --------------------

def assert_matches(serializer, data, where="response"):
    """Same keys at every level (first item of each list), so docs cannot drift."""
    from rest_framework import serializers as s
    fields = serializer.fields
    assert set(data) == set(fields), f"{where}: documented {sorted(fields)}, got {sorted(data)}"
    for name, field in fields.items():
        if isinstance(field, s.ListSerializer) and data[name]:
            assert_matches(field.child, data[name][0], f"{where}.{name}[0]")
        elif isinstance(field, s.Serializer):
            assert_matches(field, data[name], f"{where}.{name}")


@pytest.fixture
def demo(db):
    from django.contrib.auth.models import User
    call_command("seed_demo", "--end-date", "2026-12-20", "--password", "demo-pass-2026",
                 stdout=StringIO())
    return User.objects.get(username="demo")


def test_documented_shapes_match_real_responses(demo, client_for, monkeypatch):
    from datetime import date

    from transactions import dashboard, schema
    monkeypatch.setattr(dashboard, "today", lambda: date(2026, 12, 20))
    client = client_for(demo)
    cases = [
        (schema.ForecastResponseSerializer(), client.get("/api/dashboard/forecast/")),
        (schema.AnomaliesResponseSerializer(), client.get("/api/dashboard/anomalies/")),
        (schema.RecurringResponseSerializer(), client.get("/api/transactions/recurring/")),
        (schema.SuggestCategoryResponseSerializer(),
         client.post("/api/transactions/suggest-category/", {"description": "Netflix"},
                     format="json")),
    ]
    for serializer, response in cases:
        assert response.status_code == 200
        assert_matches(serializer, response.json(), type(serializer).__name__)
