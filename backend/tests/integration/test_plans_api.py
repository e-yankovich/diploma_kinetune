"""API tests of the plan endpoints and the current-coach stub (fake repositories)."""

import pytest
from sqlalchemy.exc import DBAPIError

from app.api.deps import get_account_repository
from app.core.config import get_settings
from tests.conftest import make_settings
from tests.fakes import FakeAccountRepository

PROTECTED = [
    ("GET", "/api/v1/plans"),
    ("POST", "/api/v1/plans"),
    ("GET", "/api/v1/plans/1"),
    ("PATCH", "/api/v1/plans/1"),
    ("POST", "/api/v1/plans/1/items"),
    ("PATCH", "/api/v1/plans/1/items/101"),
    ("DELETE", "/api/v1/plans/1/items/101"),
    ("POST", "/api/v1/plans/1/copies"),
    ("GET", "/api/v1/plans/1/check"),
    ("POST", "/api/v1/plans/1/finish"),
]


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

    def test_a_bearer_header_is_not_a_login(self, client):
        # only the session cookie counts; here the development coach answers
        response = client.get("/api/v1/plans", headers={"Authorization": "Bearer anything"})
        assert response.status_code == 200

    def test_openapi_marks_plan_and_library_operations_protected(self, client):
        spec = client.get("/openapi.json").json()
        assert spec["components"]["securitySchemes"]["cookieAuth"]["in"] == "cookie"
        for path in ("/api/v1/plans", "/api/v1/plans/{plan_id}", "/api/v1/exercises"):
            operation = spec["paths"][path]["get"]
            assert operation["security"] == [{"cookieAuth": []}]
            assert "401" in operation["responses"]


class TestListPlans:
    def test_returns_a_page_of_the_coach_plans(self, client):
        response = client.get("/api/v1/plans")
        assert response.status_code == 200
        body = response.json()
        assert (body["total"], body["limit"], body["offset"]) == (3, 20, 0)
        assert [p["id"] for p in body["items"]] == [1, 4, 6]  # not plan 8 of the other coach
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
        assert plans.last_filter.schedulable is False
        client.get("/api/v1/plans?schedulable=true")
        assert plans.last_filter.schedulable is True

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


class TestPlanBuilderApi:
    def test_create_plan_answers_201_with_location_and_etag(self, client):
        response = client.post("/api/v1/plans", json={"title": "Morning flow", "target_duration_min": 30})
        assert response.status_code == 201
        body = response.json()
        assert response.headers["Location"] == f"/api/v1/plans/{body['id']}"
        assert response.headers["ETag"] == f'"{body["version"]}"'
        assert (body["status"], body["display_status"], body["items"]) == ("draft", "draft", [])

    def test_get_plan_sends_the_etag(self, client):
        response = client.get("/api/v1/plans/6")
        assert response.headers["ETag"] == f'"{response.json()["version"]}"'

    def test_add_item_answers_201_with_the_whole_plan(self, client):
        response = client.post(
            "/api/v1/plans/6/items", json={"exercise_id": 7, "phase": "main", "side": "left", "reps_count": 6}
        )
        assert response.status_code == 201
        main = [i for i in response.json()["items"] if i["phase"] == "main"]
        assert [(i["exercise"]["id"], i["side"]) for i in main][-2:] == [(7, "left"), (7, "right")]

    def test_update_and_delete_item(self, client):
        response = client.patch("/api/v1/plans/6/items/603", json={"phase": "warm_up", "position": 1})
        assert response.status_code == 200
        assert [i["id"] for i in response.json()["items"]][:2] == [603, 601]
        response = client.delete("/api/v1/plans/6/items/603")
        assert response.status_code == 200 and [i["id"] for i in response.json()["items"]] == [601, 602]

    def test_update_plan_fields(self, client):
        response = client.patch("/api/v1/plans/4", json={"notes": "Shoulders and wrists"})
        assert response.status_code == 200 and response.json()["notes"] == "Shoulders and wrists"

    def test_if_match_with_the_current_version_passes_and_a_stale_one_gives_412(self, client):
        etag = client.get("/api/v1/plans/6").headers["ETag"]
        first = client.patch("/api/v1/plans/6/items/601", json={"reps_count": 25}, headers={"If-Match": etag})
        assert first.status_code == 200
        stale = client.patch("/api/v1/plans/6/items/601", json={"reps_count": 30}, headers={"If-Match": etag})
        assert stale.status_code == 412 and stale.json()["error"]["code"] == "plan_changed"
        weak = client.patch(
            "/api/v1/plans/6/items/601",
            json={"reps_count": 30},
            headers={"If-Match": f"W/{first.headers['ETag']}"},
        )
        assert weak.status_code == 200

    def test_locked_plan_gives_409_plan_locked(self, client):
        response = client.post(
            "/api/v1/plans/1/items", json={"exercise_id": 3, "phase": "main", "reps_count": 5}
        )
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "plan_locked"
        assert "duplicate it" in response.json()["error"]["message"]

    def test_copy_without_a_body_and_with_a_title(self, client):
        response = client.post("/api/v1/plans/1/copies")
        assert response.status_code == 201 and response.json()["title"] == "Hips and hamstrings (copy)"
        assert response.headers["Location"] == f"/api/v1/plans/{response.json()['id']}"
        named = client.post("/api/v1/plans/1/copies", json={"title": "Hips v2"})
        assert named.json()["title"] == "Hips v2"

    @pytest.mark.parametrize(
        "method, path",
        [
            ("PATCH", "/api/v1/plans/8"),
            ("POST", "/api/v1/plans/8/copies"),
            ("DELETE", "/api/v1/plans/8/items/801"),
            ("DELETE", "/api/v1/plans/6/items/999"),
        ],
    )
    def test_plan_of_another_coach_or_unknown_item_gives_404(self, client, method, path):
        json = {"title": "x"} if method == "PATCH" else None
        assert client.request(method, path, json=json).status_code == 404

    @pytest.mark.parametrize(
        "method, path, json, location",
        [
            ("POST", "/api/v1/plans", {"title": "   "}, "body.title"),
            ("POST", "/api/v1/plans", {"title": "x" * 121}, "body.title"),
            ("POST", "/api/v1/plans", {"title": "A", "target_duration_min": 0}, "body.target_duration_min"),
            ("POST", "/api/v1/plans", {"title": "A", "owner": 3}, "body.owner"),  # unknown field
            ("PATCH", "/api/v1/plans/4", {}, "body"),
            ("PATCH", "/api/v1/plans/4", {"title": None}, "body"),
            (
                "POST",
                "/api/v1/plans/6/items",
                {"exercise_id": 3, "phase": "middle", "reps_count": 5},
                "body.phase",
            ),
            (
                "POST",
                "/api/v1/plans/6/items",
                {"exercise_id": 3, "phase": "main", "reps_count": 0},
                "body.reps_count",
            ),
            ("POST", "/api/v1/plans/6/items", {"exercise_id": 3, "phase": "main"}, "body.reps_count"),
            (
                "POST",
                "/api/v1/plans/6/items",
                {"exercise_id": 9, "phase": "main", "reps_count": 5},
                "body.exercise_id",
            ),
            (
                "POST",
                "/api/v1/plans/6/items",
                {"exercise_id": 3, "phase": "main", "side": "left", "reps_count": 5},
                "body.side",
            ),
            ("PATCH", "/api/v1/plans/6/items/601", {"position": 9}, "body.position"),
            ("PATCH", "/api/v1/plans/6/items/601", {"reps_count": None}, "body"),
        ],
    )
    def test_invalid_input_gives_422(self, client, method, path, json, location):
        response = client.request(method, path, json=json)
        assert response.status_code == 422
        error = response.json()["error"]
        assert error["code"] == "validation_error"
        assert error["details"][0]["location"] == location

    def test_every_plan_operation_is_protected_in_openapi(self, client):
        spec = client.get("/openapi.json").json()
        operations = [
            (path, method, op)
            for path, item in spec["paths"].items()
            if path.startswith("/api/v1/plans")
            for method, op in item.items()
        ]
        assert len(operations) == 10
        for path, method, op in operations:
            assert op["security"] == [{"cookieAuth": []}], (path, method)
            assert "401" in op["responses"]


class PostgresError(Exception):
    """Like an asyncpg error: the server's message in `message`."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class DriverError(Exception):
    """Shaped like SQLAlchemy's adapted asyncpg error: sqlstate, and the asyncpg error as cause."""

    def __init__(self, sqlstate: str, message: str) -> None:
        super().__init__(f"<class 'asyncpg.exceptions.RaiseError'>: {message}")
        self.sqlstate = sqlstate
        self.__cause__ = PostgresError(message)


@pytest.mark.parametrize(
    "state, status, code",
    [
        ("P0001", 409, "conflict"),  # a trigger rule
        ("23505", 409, "conflict"),
        ("23514", 422, "validation_error"),
        ("40P01", 503, "service_unavailable"),
        ("XX000", 500, "internal_error"),
    ],
)
def test_database_errors_get_their_http_status(app, client, plans, state, status, code):
    async def failing(*_args):
        raise DBAPIError("UPDATE plan ...", {}, DriverError(state, "Plan 6 is locked: ..."))

    plans.lock_plan = failing
    response = client.patch("/api/v1/plans/6", json={"title": "x"})
    assert response.status_code == status
    error = response.json()["error"]
    assert error["code"] == code
    assert "UPDATE plan" not in error["message"]  # never SQL to the client
    if state == "P0001":
        assert error["message"] == "Plan 6 is locked: ..."


class TestCheckAndFinishApi:
    def test_check_lists_the_warnings_with_their_items(self, client):
        response = client.get("/api/v1/plans/6/check")
        assert response.status_code == 200
        body = response.json()
        assert [w["rule_id"] for w in body["warnings"]] == [1, 5, 8]
        assert body["warnings"][1]["item_ids"] == [602, 603]
        assert body["warnings"][1]["message"] == "Static exercises make up 100% of the main part (limit 40%)."

    def test_finish_without_a_body_and_then_finish_anyway(self, client):
        client.patch("/api/v1/plans/6", json={"notes": "edited"})
        first = client.post("/api/v1/plans/6/finish")
        assert first.status_code == 200
        assert first.json()["plan"]["status"] == "completed" and len(first.json()["warnings"]) == 3
        anyway = client.post(
            "/api/v1/plans/6/finish",
            json={"confirm_warnings": True},
            headers={"If-Match": first.headers["ETag"]},
        )
        assert anyway.status_code == 200 and anyway.json()["plan"]["display_status"] == "ready"
        assert anyway.headers["ETag"] == f'"{anyway.json()["plan"]["version"]}"'

    def test_finish_without_target_gives_409(self, client):
        response = client.post("/api/v1/plans/4/finish")
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "target_duration_missing"

    def test_finish_with_an_unknown_field_gives_422(self, client):
        assert client.post("/api/v1/plans/6/finish", json={"confirm": True}).status_code == 422
