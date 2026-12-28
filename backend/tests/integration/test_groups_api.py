"""API tests of the group history (US6.2) with a fake repository."""

import pytest


@pytest.mark.parametrize("path", ["/api/v1/groups/summary", "/api/v1/groups/sessions"])
class TestBothEndpoints:
    def test_need_the_coach(self, client, path):
        client.cookies.clear()
        assert client.get(path, params={"group_name": "Tuesday evening"}).status_code == 401

    @pytest.mark.parametrize("params", [{}, {"group_name": "  "}, {"group_name": "x" * 81}])
    def test_need_a_valid_name(self, client, path, params):
        response = client.get(path, params=params)
        assert response.status_code == 422
        assert response.json()["error"]["details"][0]["location"] == "query.group_name"


def test_summary(client, groups):
    body = client.get("/api/v1/groups/summary", params={"group_name": " Tuesday evening "}).json()
    assert groups.asked_name == "Tuesday evening"
    assert body == {
        "group_name": "Tuesday evening",
        "class_count": 2,
        "average_present": 7.0,
        "checkin_share": 0.857,
        "recent_class_count": 2,
        "factors": [
            {"factor": "poor_sleep", "body_area_id": None, "name": None, "class_count": 2},
            {"factor": "discomfort", "body_area_id": 9, "name": "Knee", "class_count": 1},
        ],
    }


def test_sessions_are_a_page_with_counts_only(client):
    body = client.get("/api/v1/groups/sessions", params={"group_name": "Tuesday evening", "limit": 1}).json()
    assert (body["total"], body["limit"], body["offset"]) == (1, 1, 0)
    [item] = body["items"]
    assert item["discomfort"] == [{"body_area_id": 9, "code": "knee", "name": "Knee", "count": 4}]
    assert item["accepted_changes"][0]["kind"] == "replacement"
    assert set(item) == {
        "id",
        "starts_at",
        "plan",
        "participants_present",
        "checkin_count",
        "base_count",
        "low_energy_count",
        "poor_sleep_count",
        "discomfort",
        "accepted_changes",
    }
    assert client.get("/api/v1/groups/sessions", params={"group_name": "G", "limit": 0}).status_code == 422


def test_list_of_groups(client):
    body = client.get("/api/v1/groups").json()
    assert body == {
        "items": [
            {
                "group_name": "Tuesday evening",
                "class_count": 2,
                "last_class_at": "2026-12-08T17:00:00Z",
                "next_session_at": None,
            }
        ],
        "total": 1,
        "limit": 20,
        "offset": 0,
    }
    client.cookies.clear()
    assert client.get("/api/v1/groups").status_code == 401
