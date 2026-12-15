"""API tests of the plan endpoints and the current-coach stub (fake repositories)."""

import pytest

from app.api.deps import get_account_repository
from app.core.config import get_settings
from tests.conftest import make_settings
from tests.fakes import FakeAccountRepository

PROTECTED = [("GET", "/api/v1/plans"), ("GET", "/api/v1/plans/1")]


class TestCurrentCoach:
    @pytest.mark.parametrize("method, path", PROTECTED)
    def test_without_a_development_coach_every_plan_endpoint_answers_401(self, app, client, method, path):
        app.dependency_overrides[get_settings] = lambda: make_settings(dev_coach_id=None)
        response = client.request(method, path)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "unauthorized"

    def test_an_inactive_or_unknown_coach_answers_401(self, app, client):
        # the repository returns only active accounts with the coach role
        app.dependency_overrides[get_account_repository] = lambda: FakeAccountRepository(coaches={})
        assert client.get("/api/v1/plans").status_code == 401

    def test_the_token_is_not_checked_yet(self, client):
        response = client.get("/api/v1/plans", headers={"Authorization": "Bearer anything"})
        assert response.status_code == 200

    def test_openapi_marks_plan_operations_protected_and_library_public(self, client):
        spec = client.get("/openapi.json").json()
        assert spec["components"]["securitySchemes"]["bearerAuth"]["scheme"] == "bearer"
        for path in ("/api/v1/plans", "/api/v1/plans/{plan_id}"):
            operation = spec["paths"][path]["get"]
            assert operation["security"] == [{"bearerAuth": []}]
            assert "401" in operation["responses"]
        assert spec["paths"]["/api/v1/exercises"]["get"]["security"] == []


class TestListPlans:
    def test_returns_a_page_of_the_coach_plans(self, client):
        response = client.get("/api/v1/plans")
        assert response.status_code == 200
        body = response.json()
        assert (body["total"], body["limit"], body["offset"]) == (2, 20, 0)
        assert [p["id"] for p in body["items"]] == [1, 4]  # not plan 8 of the other coach
        first = body["items"][0]
        assert (first["status"], first["display_status"]) == ("reviewed", "locked")
        assert first["duration_sec"] == 108

    def test_query_parameters_reach_the_service(self, client, plans):
        client.get("/api/v1/plans?q=hips&display_status=ready&sort=title&limit=5&offset=10")
        assert (plans.last_filter.q, plans.last_filter.display_status, plans.last_filter.sort) == (
            "hips",
            "ready",
            "title",
        )
        assert (plans.last_page.limit, plans.last_page.offset) == (5, 10)

    def test_defaults(self, client, plans):
        client.get("/api/v1/plans")
        assert plans.last_filter.display_status is None and plans.last_filter.sort == "recently_used"

    @pytest.mark.parametrize(
        "query, location",
        [
            ("display_status=completed", "query.display_status"),  # a database status, not a display one
            ("sort=newest", "query.sort"),
            ("q=a", "query.q"),
            ("limit=101", "query.limit"),
        ],
    )
    def test_invalid_parameters_give_422(self, client, query, location):
        response = client.get(f"/api/v1/plans?{query}")
        assert response.status_code == 422
        assert response.json()["error"]["details"][0]["location"] == location


class TestGetPlan:
    def test_returns_the_plan_with_items(self, client):
        response = client.get("/api/v1/plans/1")
        assert response.status_code == 200
        body = response.json()
        assert [i["id"] for i in body["items"]] == [101, 107, 108]
        assert body["items"][1]["exercise"]["name"] == "Half Split Hamstring Stretch – Static"
        assert {"notes", "created_at", "target_duration_min", "is_locked"} <= set(body)

    @pytest.mark.parametrize("plan_id", [8, 999])
    def test_plan_of_another_coach_or_missing_gives_404(self, client, plan_id):
        response = client.get(f"/api/v1/plans/{plan_id}")
        assert response.status_code == 404
        assert response.json()["error"]["message"] == f"Plan {plan_id} does not exist"

    def test_invalid_id_gives_422(self, client):
        assert client.get("/api/v1/plans/0").status_code == 422
