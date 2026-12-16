"""API tests of the public check-in form (fake repository)."""

import logging

import pytest

from app.core.config import get_settings
from tests.conftest import make_settings
from tests.fakes import CLOSED_TOKEN, FULL_TOKEN, OPEN_TOKEN

ANSWER = {"energy": "normal", "poor_sleep": False, "discomfort": [9], "language": "en"}


def test_public_no_coach_needed_and_marked_public(app, client):
    app.dependency_overrides[get_settings] = lambda: make_settings(dev_coach_id=None)
    assert client.get(f"/api/v1/checkin/{OPEN_TOKEN}").status_code == 200
    assert client.post(f"/api/v1/checkin/{OPEN_TOKEN}", json=ANSWER).status_code == 204
    spec = client.get("/openapi.json").json()
    assert spec["info"]["version"] == "0.10.0"
    for method in ("get", "post"):
        assert spec["paths"]["/api/v1/checkin/{token}"][method]["security"] == []


def test_form(client):
    body = client.get(f"/api/v1/checkin/{OPEN_TOKEN}").json()
    assert body == {
        "status": "open",
        "coach_name": "Laura (demo coach)",
        "starts_at": "2026-12-15T17:00:00Z",
        "body_areas": [
            {"id": 6, "code": "lower_back", "name_en": "Lower back", "name_ru": "Поясница"},
            {"id": 9, "code": "knee", "name_en": "Knee", "name_ru": "Колено"},
        ],
    }
    assert client.get(f"/api/v1/checkin/{FULL_TOKEN}").json()["status"] == "closed"


@pytest.mark.parametrize(
    "token, status",
    [("x" * 43, 404), ("short", 422), ("a" * 42 + "!", 422)],
)
def test_unknown_or_malformed_token(client, token, status):
    response = client.get(f"/api/v1/checkin/{token}")
    assert response.status_code == status


def test_submit_answers_204_without_a_body(client, checkins):
    response = client.post(f"/api/v1/checkin/{OPEN_TOKEN}", json=ANSWER)
    assert response.status_code == 204 and response.content == b""
    assert checkins.added == [(1, {"energy": "normal", "poor_sleep": False, "language": "en"}, [9])]


@pytest.mark.parametrize(
    "change, location",
    [
        ({"energy": "tired"}, "body.energy"),
        ({"poor_sleep": None}, "body.poor_sleep"),
        ({"language": "de"}, "body.language"),
        ({"discomfort": [0]}, "body.discomfort.0"),
        ({"discomfort": list(range(1, 12))}, "body.discomfort"),
        ({"discomfort": [7]}, "body.discomfort"),  # not a body part of the form
        ({"name": "Anna"}, "body.name"),  # no free text, no personal data
    ],
)
def test_invalid_answers_are_422(client, checkins, change, location):
    response = client.post(f"/api/v1/checkin/{OPEN_TOKEN}", json={**ANSWER, **change})
    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["location"] == location
    assert checkins.added == []


@pytest.mark.parametrize("token, code", [(CLOSED_TOKEN, "checkin_closed"), (FULL_TOKEN, "checkin_full")])
def test_closed_and_full_are_409(client, token, code):
    response = client.post(f"/api/v1/checkin/{token}", json=ANSWER)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == code
    assert "session" not in response.json()["error"]["message"].lower()


def test_the_token_is_not_logged(client, caplog):
    with caplog.at_level(logging.INFO, logger="kinetune.request"):
        client.post(f"/api/v1/checkin/{OPEN_TOKEN}", json=ANSWER)
    paths = [r.path for r in caplog.records if r.name == "kinetune.request"]
    assert paths == ["/api/v1/checkin/***"]
    assert all(not hasattr(r, "client") for r in caplog.records)
