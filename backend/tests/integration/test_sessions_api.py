"""API tests of the session endpoints (fake repository, fixed clock: Tue 15 Dec 2026, 12:00)."""

import pytest

from app.core.rate_limit import AGENT_RUNS_PER_HOUR
from app.repositories.session_repository import ClassExerciseRow, ClassItemRow, ClassVersionRow
from tests.fakes import card

PROTECTED = [
    ("GET", "/api/v1/sessions"),
    ("GET", "/api/v1/sessions/groups"),
    ("POST", "/api/v1/sessions"),
    ("GET", "/api/v1/sessions/1"),
    ("PATCH", "/api/v1/sessions/1"),
    ("DELETE", "/api/v1/sessions/1"),
    ("POST", "/api/v1/sessions/1/close"),
    ("GET", "/api/v1/sessions/1/checkins/count"),
    ("GET", "/api/v1/sessions/1/checkins/summary"),
    ("GET", "/api/v1/sessions/1/recommendations"),
    ("POST", "/api/v1/sessions/1/recommendations/7/decision"),
    ("DELETE", "/api/v1/sessions/1/recommendations/7/decision"),
    ("POST", "/api/v1/sessions/1/finish-preparation"),
    ("GET", "/api/v1/sessions/1/plan"),
    ("POST", "/api/v1/sessions/1/finish"),
    ("GET", "/api/v1/sessions/1/agent"),
    ("POST", "/api/v1/sessions/1/agent"),
]
NEW = {"plan_id": 3, "group_name": "Evening flow", "starts_at": "2026-12-22T19:00:00+02:00"}


@pytest.mark.parametrize("method, path", PROTECTED)
def test_every_session_endpoint_needs_the_coach(client, method, path):
    client.cookies.clear()
    assert client.request(method, path).status_code == 401


def test_openapi_marks_session_operations_protected(client):
    spec = client.get("/openapi.json").json()
    for path, operations in spec["paths"].items():
        if path.startswith("/api/v1/sessions"):
            for method, op in operations.items():
                assert op["security"] == [{"cookieAuth": []}], (path, method)


class TestList:
    def test_upcoming_by_default_with_display_status_and_plan(self, client, sessions):
        body = client.get("/api/v1/sessions").json()
        assert sessions.last_scope == "upcoming"
        assert body["total"] == 2
        today, later = body["items"]
        assert today["display_status"] == "checkin_open"
        assert later["display_status"] == "scheduled"
        assert today["ends_at"] == "2026-12-15T17:45:00Z"
        assert today["plan"] == {
            "id": 1,
            "title": "Hips and hamstrings",
            "status": "reviewed",
            "display_status": "ready",
            "duration_sec": 2700,
            "item_count": 16,
        }
        assert "checkin_token" not in today  # only in the detail

    def test_past_scope_and_invalid_scope(self, client, sessions):
        assert client.get("/api/v1/sessions?scope=past&limit=1").json()["limit"] == 1
        assert sessions.last_scope == "past"
        assert client.get("/api/v1/sessions?scope=later").status_code == 422

    def test_group_suggestions_are_not_taken_for_a_session_id(self, client):
        assert client.get("/api/v1/sessions/groups?q=even").json() == ["Tuesday evening"]
        assert client.get("/api/v1/sessions/groups?q=").status_code == 422


class TestCreate:
    def test_created_with_location_and_token(self, client):
        response = client.post("/api/v1/sessions", json=NEW)
        assert response.status_code == 201
        body = response.json()
        assert response.headers["Location"] == f"/api/v1/sessions/{body['id']}"
        assert len(body["checkin_token"]) == 43
        assert body["status"] == "open" and body["participants_present"] is None

    @pytest.mark.parametrize(
        "change, location",
        [
            ({"starts_at": "2026-12-22T19:00:00"}, "body.starts_at"),  # no time zone
            ({"group_name": "   "}, "body.group_name"),
            ({"group_name": "x" * 81}, "body.group_name"),
            ({"plan_id": 0}, "body.plan_id"),
            ({"starts_at": "2026-12-14T19:00:00+02:00"}, "body.starts_at"),  # a past day
            ({"plan_id": 404}, "body.plan_id"),  # unknown plan
            ({"extra": 1}, "body.extra"),
        ],
    )
    def test_invalid_input_is_422(self, client, change, location):
        response = client.post("/api/v1/sessions", json={**NEW, **change})
        assert response.status_code == 422
        assert response.json()["error"]["details"][0]["location"] == location

    def test_a_draft_plan_is_409(self, client):
        response = client.post("/api/v1/sessions", json={**NEW, "plan_id": 5})
        assert response.status_code == 409
        assert response.json()["error"]["code"] == "plan_not_ready"


class TestOneSession:
    def test_get_and_404(self, client):
        assert client.get("/api/v1/sessions/1").json()["checkin_count"] == 4
        response = client.get("/api/v1/sessions/77")
        assert response.status_code == 404 and response.json()["error"]["code"] == "not_found"
        assert client.get("/api/v1/sessions/0").status_code == 422

    def test_patch_and_its_conflicts(self, client):
        assert (
            client.patch("/api/v1/sessions/2", json={"group_name": "Weekend"}).json()["group_name"]
            == "Weekend"
        )
        moved = client.patch("/api/v1/sessions/1", json={"starts_at": "2026-12-16T19:00:00+02:00"})
        assert moved.status_code == 409 and moved.json()["error"]["code"] == "session_date_fixed"
        early = client.patch("/api/v1/sessions/1", json={"participants_present": 5})
        assert early.json()["error"]["code"] == "session_not_editable"

    def test_delete(self, client):
        refused = client.delete("/api/v1/sessions/1")
        assert refused.status_code == 409 and refused.json()["error"]["code"] == "session_has_checkins"
        response = client.delete("/api/v1/sessions/2")
        assert response.status_code == 204 and response.content == b""
        assert client.get("/api/v1/sessions/2").status_code == 404


class TestCheckin:
    def test_close_with_participants_present(self, client):
        assert client.post("/api/v1/sessions/1/close", json={}).status_code == 422
        assert client.post("/api/v1/sessions/1/close", json={"participants_present": 0}).status_code == 422
        response = client.post("/api/v1/sessions/1/close", json={"participants_present": 8})
        assert response.status_code == 200
        assert (response.json()["status"], response.json()["participants_present"]) == ("closed", 8)
        again = client.post("/api/v1/sessions/1/close", json={"participants_present": 8})
        assert again.status_code == 409 and again.json()["error"]["code"] == "checkin_closed"
        changed = client.patch("/api/v1/sessions/1", json={"participants_present": 9})
        assert changed.json()["participants_present"] == 9

    def test_count_is_only_a_number(self, client):
        assert client.get("/api/v1/sessions/1/checkins/count").json() == {"count": 4, "status": "open"}

    def test_summary_has_only_counts(self, client):
        body = client.get("/api/v1/sessions/1/checkins/summary").json()
        assert set(body) == {
            "session_id",
            "status",
            "checkin_count",
            "participants_present",
            "base_count",
            "checkins_exceed_present",
            "low_energy_count",
            "poor_sleep_count",
            "discomfort",
        }
        assert body["discomfort"][0] == {
            "body_area_id": 1,
            "code": "lower_back",
            "name": "Lower back",
            "count": 2,
        }


class TestRecommendations:
    def test_empty_while_the_checkin_is_open(self, client):
        body = client.get("/api/v1/sessions/1/recommendations").json()
        assert body["items"] == [] and body["most_of_main_part_affected"] is False
        assert set(body) == {
            "session_id",
            "set",
            "agent",
            "status",
            "base_count",
            "checkin_count",
            "most_of_main_part_affected",
            "items",
        }

    def test_unknown_session_is_404(self, client):
        assert client.get("/api/v1/sessions/999/recommendations").status_code == 404


class TestDecisions:
    @pytest.fixture(autouse=True)
    def closed_with_cards(self, client, recommendations):
        client.post("/api/v1/sessions/1/close", json={"participants_present": 4})
        recommendations.rows[1] = [card(7, 1), card(8, 2, rule_id=11)]

    def test_decide_undo_and_finish(self, client):
        url = "/api/v1/sessions/1/recommendations/{}/decision"
        body = client.post(url.format(7), json={"decision": "accepted"}).json()
        assert [c["decision"] for c in body["items"]] == ["accepted", None]
        again = client.post(url.format(7), json={"decision": "declined"})
        assert again.status_code == 409 and again.json()["error"]["code"] == "already_decided"

        early = client.post("/api/v1/sessions/1/finish-preparation", json={})
        assert early.status_code == 409 and early.json()["error"]["code"] == "recommendations_undecided"

        assert client.delete(url.format(7)).json()["items"][0]["decision"] is None
        client.post(url.format(7), json={"decision": "declined"})
        client.post(url.format(8), json={"decision": "accepted"})
        done = client.post("/api/v1/sessions/1/finish-preparation", json={})
        assert done.status_code == 200
        assert (done.json()["session"]["status"], done.json()["warnings"]) == ("reviewed", [])
        late = client.delete(url.format(7))
        assert late.status_code == 409 and late.json()["error"]["code"] == "session_not_editable"

    @pytest.mark.parametrize("body", [{}, {"decision": "maybe"}, {"decision": "accepted", "note": "x"}])
    def test_invalid_decision_body_is_422(self, client, body):
        assert client.post("/api/v1/sessions/1/recommendations/7/decision", json=body).status_code == 422

    def test_unknown_recommendation_is_404(self, client):
        response = client.post(
            "/api/v1/sessions/1/recommendations/99/decision", json={"decision": "accepted"}
        )
        assert response.status_code == 404

    def test_a_new_number_present_with_decisions_needs_confirmation(self, client):
        client.post("/api/v1/sessions/1/recommendations/7/decision", json={"decision": "accepted"})
        refused = client.patch("/api/v1/sessions/1", json={"participants_present": 6})
        assert refused.status_code == 409 and refused.json()["error"]["code"] == "decisions_exist"
        confirmed = client.patch(
            "/api/v1/sessions/1", json={"participants_present": 6, "confirm_recalculation": True}
        )
        assert confirmed.status_code == 200 and confirmed.json()["participants_present"] == 6


class TestClassView:
    def test_the_plan_with_the_decisions(self, client, sessions):
        neck = ClassExerciseRow(1, "Neck Circles – Dynamic", True)
        legs = ClassExerciseRow(2, "Leg Swings", False)
        pigeon = ClassExerciseRow(30, "Pigeon Stretch – Dynamic", False)
        sessions.class_items[1] = [
            ClassItemRow(
                101, "warm_up", 1, "both", neck, 20, 80, None, [ClassVersionRow(legs, 10, 40)], False
            ),
            ClassItemRow(112, "main", 1, "left", pigeon, 6, 90, None, [], True),
        ]
        body = client.get("/api/v1/sessions/1/plan").json()
        assert (body["session_id"], body["status"], body["duration_sec"]) == (1, "open", 170)
        first, second = body["items"]
        assert first == {
            "plan_item_id": 101,
            "phase": "warm_up",
            "position": 1,
            "side": "both",
            "exercise": {"id": 1, "name": "Neck Circles – Dynamic", "is_symmetric": True},
            "reps_count": 20,
            "duration_sec": 80,
            "replaced_exercise": None,
            "alternatives": [
                {
                    "exercise": {"id": 2, "name": "Leg Swings", "is_symmetric": False},
                    "reps_count": 10,
                    "duration_sec": 40,
                }
            ],
            "keep_in_mind": False,
        }
        assert second["keep_in_mind"] is True

    def test_unknown_session_is_404(self, client):
        assert client.get("/api/v1/sessions/999/plan").status_code == 404


class TestFinishClass:
    def test_a_class_without_checkins_is_finished_with_the_number_present(self, client):
        missing = client.post("/api/v1/sessions/2/finish", json={})
        assert missing.status_code == 422
        assert missing.json()["error"]["details"][0]["location"] == "body.participants_present"
        done = client.post("/api/v1/sessions/2/finish", json={"participants_present": 5})
        assert done.status_code == 200
        assert (done.json()["status"], done.json()["display_status"]) == ("done", "completed")
        again = client.post("/api/v1/sessions/2/finish", json={})
        assert again.status_code == 409 and again.json()["error"]["code"] == "session_not_editable"

    def test_open_with_checkins_is_refused(self, client):
        response = client.post("/api/v1/sessions/1/finish", json={"participants_present": 4})
        assert response.status_code == 409 and response.json()["error"]["code"] == "session_not_editable"

    @pytest.mark.parametrize("body", [{"participants_present": 0}, {"participants_present": 201}, {"x": 1}])
    def test_invalid_body_is_422(self, client, body):
        assert client.post("/api/v1/sessions/2/finish", json=body).status_code == 422


class TestAgent:
    """The endpoints of the agent; the run itself is in test_agent_service.py."""

    URL = "/api/v1/sessions/1/agent"

    @pytest.fixture(autouse=True)
    def closed_with_a_card(self, client, recommendations):
        client.post("/api/v1/sessions/1/close", json={"participants_present": 4})
        recommendations.rows[1] = [card(7, 1)]

    def test_without_a_language_model(self, client):
        assert client.get(self.URL).json() == {"is_available": False, "has_set": False, "run": None}
        answer = client.post(self.URL, json={})
        assert answer.status_code == 503 and answer.json()["error"]["code"] == "ai_unavailable"

    def test_start_and_watch(self, client, with_agent):
        answer = client.post(self.URL, json={"wish": "  Stay on   the mat "})
        assert answer.status_code == 202 and with_agent == [1]
        assert answer.json()["run"]["status"] == "running"
        run = client.get(self.URL).json()["run"]
        assert (run["id"], run["wish"], run["steps"]) == (1, "Stay on the mat", [])
        again = client.post(self.URL, json={})
        assert again.status_code == 409 and again.json()["error"]["code"] == "agent_running"

    @pytest.mark.parametrize("body", [{"wish": "x" * 301}, {"wish": "a\u0000b"}, {"wish": 5}, {"model": "x"}])
    def test_invalid_body_is_422(self, client, with_agent, body):
        assert client.post(self.URL, json=body).status_code == 422
        assert with_agent == []

    def test_an_empty_wish_is_no_wish(self, client, with_agent):
        assert client.post(self.URL, json={"wish": "   "}).json()["run"]["wish"] is None

    def test_limit_per_coach(self, client, app, with_agent):
        for _ in range(AGENT_RUNS_PER_HOUR):
            app.state.rate_limits.agent.hit("coach:2")
        answer = client.post(self.URL, json={})
        assert answer.status_code == 429 and int(answer.headers["Retry-After"]) > 0

    def test_the_ai_list_and_finishing_with_it(self, client, recommendations):
        url = "/api/v1/sessions/1/recommendations"
        assert client.get(url, params={"set": "ai"}).status_code == 404
        assert client.get(url, params={"set": "both"}).status_code == 422
        finish = "/api/v1/sessions/1/finish-preparation"
        missing = client.post(finish, json={"recommendation_set": "ai"})
        assert missing.status_code == 409 and missing.json()["error"]["code"] == "ai_set_missing"

        recommendations.ai_rows[1] = [card(20, 1)]
        body = client.get(url, params={"set": "ai"}).json()
        assert body["set"] == "ai" and body["items"][0]["same_as_rules"] is True
        client.post(f"{url}/20/decision", json={"decision": "accepted"})
        finished = client.post(finish, json={"recommendation_set": "ai"})
        assert finished.status_code == 200
        assert finished.json()["session"]["recommendation_set"] == "ai"
