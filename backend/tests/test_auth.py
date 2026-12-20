"""Registration, login (JWT pair), refresh, and what an unauthenticated client may do."""
import pytest
from django.contrib.auth.models import User
from rest_framework.test import APIClient

REGISTER = "/api/auth/register/"
LOGIN = "/api/auth/login/"
REFRESH = "/api/auth/token/refresh/"
STRONG = "correct-horse-battery-9"


@pytest.fixture
def anon():
    return APIClient()


# --- registration ---------------------------------------------------------

@pytest.mark.django_db
def test_register_creates_user_with_hashed_password(anon):
    response = anon.post(REGISTER, {"username": "carol", "email": "carol@example.com",
                                    "password": STRONG}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["username"] == "carol"
    assert "password" not in body  # write-only
    user = User.objects.get(username="carol")
    assert user.password != STRONG and user.check_password(STRONG)


@pytest.mark.django_db
def test_register_email_is_optional(anon):
    response = anon.post(REGISTER, {"username": "dave", "password": STRONG}, format="json")
    assert response.status_code == 201


@pytest.mark.django_db
def test_register_rejects_duplicate_username(anon, alice):
    response = anon.post(REGISTER, {"username": "alice", "password": STRONG}, format="json")
    assert response.status_code == 400
    assert "username" in response.json()


@pytest.mark.django_db
@pytest.mark.parametrize("missing", ["username", "password"])
def test_register_requires_username_and_password(anon, missing):
    data = {"username": "erin", "password": STRONG}
    del data[missing]
    response = anon.post(REGISTER, data, format="json")
    assert response.status_code == 400
    assert missing in response.json()


@pytest.mark.django_db
def test_register_rejects_invalid_email(anon):
    response = anon.post(REGISTER, {"username": "frank", "email": "not-an-email",
                                    "password": STRONG}, format="json")
    assert response.status_code == 400
    assert "email" in response.json()


# --- login and refresh ------------------------------------------------------

@pytest.mark.django_db
def test_login_returns_access_and_refresh_tokens(anon, alice):
    response = anon.post(LOGIN, {"username": "alice", "password": "alice-pass-123"}, format="json")
    assert response.status_code == 200
    assert set(response.json()) == {"access", "refresh"}


@pytest.mark.django_db
def test_login_with_wrong_password_is_401(anon, alice):
    response = anon.post(LOGIN, {"username": "alice", "password": "nope"}, format="json")
    assert response.status_code == 401
    assert "access" not in response.json()


@pytest.mark.django_db
def test_login_unknown_user_is_401(anon):
    response = anon.post(LOGIN, {"username": "ghost", "password": "whatever"}, format="json")
    assert response.status_code == 401


@pytest.mark.django_db
def test_access_token_authenticates_requests(anon, alice):
    access = anon.post(LOGIN, {"username": "alice", "password": "alice-pass-123"},
                       format="json").json()["access"]
    anon.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    assert anon.get("/api/transactions/").status_code == 200


@pytest.mark.django_db
def test_refresh_token_gives_a_new_access_token(anon, alice):
    tokens = anon.post(LOGIN, {"username": "alice", "password": "alice-pass-123"},
                       format="json").json()
    response = anon.post(REFRESH, {"refresh": tokens["refresh"]}, format="json")
    assert response.status_code == 200
    anon.credentials(HTTP_AUTHORIZATION=f"Bearer {response.json()['access']}")
    assert anon.get("/api/transactions/").status_code == 200


@pytest.mark.django_db
def test_access_token_cannot_be_used_as_refresh_token(anon, alice):
    tokens = anon.post(LOGIN, {"username": "alice", "password": "alice-pass-123"},
                       format="json").json()
    response = anon.post(REFRESH, {"refresh": tokens["access"]}, format="json")
    assert response.status_code == 401


# --- unauthenticated access -------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("url", ["/api/transactions/", "/api/categories/"])
def test_api_requires_authentication(anon, url):
    assert anon.get(url).status_code == 401
    assert anon.post(url, {}, format="json").status_code == 401


@pytest.mark.django_db
def test_garbage_token_is_rejected(anon):
    anon.credentials(HTTP_AUTHORIZATION="Bearer not.a.jwt")
    assert anon.get("/api/transactions/").status_code == 401


# --- password strength --------------------------------------------------------

@pytest.mark.django_db
@pytest.mark.parametrize("weak", ["1", "password", "12345678", "grace"])
def test_register_enforces_password_validators(anon, weak):
    """settings.AUTH_PASSWORD_VALIDATORS must apply to the API, not only to the admin."""
    response = anon.post(REGISTER, {"username": "grace", "password": weak}, format="json")
    assert response.status_code == 400
    assert "password" in response.json()
    assert not User.objects.filter(username="grace").exists()
