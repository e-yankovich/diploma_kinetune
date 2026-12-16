"""Coach login, logout and the NFR5 check over every operation of the API.

NFR5: 100 % of the coach endpoints reject unauthenticated requests. The test
walks the routes of the application itself, so a new endpoint is covered
without being listed here; only the public operations are listed, and any
other operation must answer 401 without a valid session cookie.
"""

import re
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.routing import APIRoute, iter_route_contexts

from app.api.auth import SESSION_COOKIE
from app.api.deps import get_account_repository
from app.core.config import get_settings
from app.core.security import TOKEN_LIFETIME, hash_password, issue_token
from tests.conftest import make_settings
from tests.fakes import COACH, FakeAccountRepository

SECRET = "t" * 40
PASSWORD = "Test-Only-2026!"
PASSWORD_HASH = hash_password(PASSWORD)
LOGIN = {"email": "laura@kinetune.test", "password": PASSWORD}
CHECKIN_TOKEN = "A" * 43

# the only operations without a coach session (method, path template)
PUBLIC_OPERATIONS = {
    ("GET", "/health"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/checkin/{token}"),
    ("POST", "/api/v1/checkin/{token}"),
}


@pytest.fixture
def accounts() -> FakeAccountRepository:
    return FakeAccountRepository(password_hashes={COACH.id: PASSWORD_HASH})


@pytest.fixture(autouse=True)
def real_login(app, accounts):
    """The production configuration: no development coach, a fixed signing key."""
    app.dependency_overrides[get_settings] = lambda: make_settings(dev_coach_id=None, jwt_secret=SECRET)
    app.dependency_overrides[get_account_repository] = lambda: accounts


def operations(app) -> list[tuple[str, str]]:
    """Every API operation of the application, also of the included routers."""
    return sorted(
        (method, route.path)
        for route in iter_route_contexts(app.routes)
        if isinstance(route.original_route, APIRoute)
        for method in route.methods
    )


def concrete(path: str) -> str:
    path = path.replace("{token}", CHECKIN_TOKEN)
    return re.sub(r"\{[a-z_]+\}", "1", path)


def valid_cookie(issued: datetime | None = None) -> dict[str, str]:
    return {SESSION_COOKIE: issue_token(COACH.id, SECRET, issued or datetime.now(UTC))}


class TestNfr5:
    def test_the_public_operations_exist(self, app):
        assert set(operations(app)) >= PUBLIC_OPERATIONS

    def test_every_coach_operation_rejects_a_request_without_a_session(self, app, client):
        protected = [op for op in operations(app) if op not in PUBLIC_OPERATIONS]
        assert len(protected) >= 24  # library 4, plans 10, sessions 9, account 1 (Dec 2026)
        for method, path in protected:
            response = client.request(method, concrete(path), json={})
            assert response.status_code == 401, (method, path, response.text)
            assert response.json()["error"]["code"] == "unauthorized"

    @pytest.mark.parametrize(
        "cookie",
        [
            "garbage",
            issue_token(COACH.id, "another key of forty characters ........", datetime.now(UTC)),
            issue_token(COACH.id, SECRET, datetime.now(UTC) - TOKEN_LIFETIME - timedelta(minutes=1)),
            issue_token(99, SECRET, datetime.now(UTC)),  # unknown or inactive coach
            issue_token(COACH.id, SECRET, COACH.password_changed_at - timedelta(seconds=1)),
        ],
    )
    def test_every_coach_operation_rejects_an_invalid_session(self, app, client, cookie):
        client.cookies.set(SESSION_COOKIE, cookie)
        for method, path in operations(app):
            if (method, path) not in PUBLIC_OPERATIONS:
                assert client.request(method, concrete(path), json={}).status_code == 401, (method, path)

    def test_an_invalid_cookie_never_falls_back_to_the_development_coach(self, app, client):
        development = make_settings(dev_coach_id=COACH.id, jwt_secret=SECRET)
        app.dependency_overrides[get_settings] = lambda: development
        assert client.get("/api/v1/plans").status_code == 200  # no cookie: development coach
        client.cookies.set(SESSION_COOKIE, "garbage")
        assert client.get("/api/v1/plans").status_code == 401

    def test_openapi_marks_exactly_the_public_operations_public(self, app, client):
        spec = client.get("/openapi.json").json()
        assert spec["components"]["securitySchemes"]["cookieAuth"] == {
            "type": "apiKey",
            "in": "cookie",
            "name": SESSION_COOKIE,
            "description": spec["components"]["securitySchemes"]["cookieAuth"]["description"],
        }
        for method, path in operations(app):
            operation = spec["paths"][path][method.lower()]
            if (method, path) in PUBLIC_OPERATIONS:
                assert operation["security"] == [], (method, path)
            else:
                assert operation["security"] == [{"cookieAuth": []}], (method, path)
                assert "401" in operation["responses"], (method, path)


class TestLogin:
    def test_sets_an_httponly_strict_cookie_and_returns_the_coach(self, client, accounts):
        response = client.post("/api/v1/auth/login", json=LOGIN)
        assert response.status_code == 200
        assert response.json() == {
            "id": 2,
            "email": "laura@kinetune.test",
            "display_name": "Laura (demo coach)",
        }
        cookie = response.headers["set-cookie"]
        assert cookie.startswith(f"{SESSION_COOKIE}=")
        for part in ("HttpOnly", "Path=/api", "SameSite=strict", f"Max-Age={7 * 24 * 3600}"):
            assert part in cookie
        assert "Secure" not in cookie  # development settings
        assert response.headers["cache-control"] == "no-store"
        assert accounts.logins == [COACH.id]
        # the token is in the cookie only, never in the body
        assert client.cookies[SESSION_COOKIE] not in response.text

    def test_secure_cookie_when_configured(self, app, client):
        app.dependency_overrides[get_settings] = lambda: make_settings(jwt_secret=SECRET, cookie_secure=True)
        assert "Secure" in client.post("/api/v1/auth/login", json=LOGIN).headers["set-cookie"]

    def test_the_cookie_opens_the_coach_endpoints(self, client):
        assert client.get("/api/v1/auth/me").status_code == 401
        client.post("/api/v1/auth/login", json=LOGIN)
        assert client.get("/api/v1/auth/me").json()["email"] == "laura@kinetune.test"
        assert client.get("/api/v1/plans").status_code == 200
        assert client.get("/api/v1/exercises").status_code == 200

    @pytest.mark.parametrize(
        "body",
        [
            {"email": "laura@kinetune.test", "password": "wrong password"},
            {"email": "nobody@kinetune.test", "password": PASSWORD},
        ],
    )
    def test_wrong_email_or_password_gives_the_same_answer(self, client, body):
        response = client.post("/api/v1/auth/login", json=body)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "invalid_credentials"
        assert response.json()["error"]["message"] == "Wrong email or password"
        assert "set-cookie" not in response.headers

    def test_an_inactive_coach_cannot_log_in(self, client, accounts):
        accounts.coaches.clear()
        assert client.post("/api/v1/auth/login", json=LOGIN).status_code == 401

    @pytest.mark.parametrize(
        "body",
        [{}, {"email": "laura@kinetune.test"}, {**LOGIN, "password": "x" * 257}, {**LOGIN, "remember": True}],
    )
    def test_invalid_body_is_422(self, client, body):
        assert client.post("/api/v1/auth/login", json=body).status_code == 422


class TestOrigin:
    def test_login_from_another_site_is_refused(self, client):
        response = client.post("/api/v1/auth/login", json=LOGIN, headers={"Origin": "https://evil.example"})
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "origin_not_allowed"

    def test_a_write_from_another_site_is_refused_even_with_a_valid_cookie(self, client):
        client.cookies.set(SESSION_COOKIE, valid_cookie()[SESSION_COOKIE])
        for origin in ("https://evil.example", "null", "http://testserver:8080"):
            response = client.post("/api/v1/plans", json={"title": "x"}, headers={"Origin": origin})
            assert response.status_code == 403, origin

    def test_same_origin_and_reads_are_allowed(self, client):
        client.cookies.set(SESSION_COOKIE, valid_cookie()[SESSION_COOKIE])
        same_site = {"Origin": "http://testserver"}
        assert client.post("/api/v1/auth/login", json=LOGIN, headers=same_site).status_code == 200
        # GET is never refused by origin (no state change)
        assert client.get("/api/v1/plans", headers={"Origin": "https://evil.example"}).status_code == 200


class TestLogout:
    def test_removes_the_cookie(self, client):
        client.post("/api/v1/auth/login", json=LOGIN)
        response = client.post("/api/v1/auth/logout")
        assert response.status_code == 204
        assert response.headers["set-cookie"].startswith(f'{SESSION_COOKIE}="";')
        assert "Max-Age=0" in response.headers["set-cookie"]
        assert client.get("/api/v1/auth/me").status_code == 401

    def test_works_without_a_session(self, client):
        assert client.post("/api/v1/auth/logout").status_code == 204
