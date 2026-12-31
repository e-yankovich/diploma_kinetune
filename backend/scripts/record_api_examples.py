"""Record real requests and answers of the API as the examples of the OpenAPI document.

Walks through the API like a client: login, library, plan builder, one class from the
session to "Finish class", group history. Every operation is called on a running stack
with the test data; its request and answer go to app/api/examples.json, from where
app.api.openapi puts them into the specification (Swagger UI shows them).

Only for a throw-away stack with the test data: the script creates plans and sessions.

    python scripts/record_api_examples.py http://localhost:8000

The operations of the recommendation agent need a language model, so they are not
recorded: their examples in the file are written by hand and kept. The contract
tests check all examples against the specification.
"""

import json
import sys
from datetime import UTC, datetime, timedelta
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, Request, build_opener

TARGET = Path(__file__).resolve().parents[1] / "app" / "api" / "examples.json"
EMAIL, PASSWORD = "laura@kinetune.test", "Test-Only-2026!"
KEEP = 2  # longer lists are shortened to this many entries
TOKEN = "YzW6HfzlJQIXblAEC3gQ6PF-_UJj0kJaIoICgH6jyqY"  # the token of docs/api
WHOLE = {"factors", "families", "discomfort"}  # short lists that stay complete

opener = build_opener(HTTPCookieProcessor(CookieJar()))
base = ""
examples: dict[str, dict] = {}


def shorten(value, key: str = ""):
    if isinstance(value, dict):
        return {k: shorten(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [shorten(v) for v in (value if key in WHOLE else value[:KEEP])]
    return value


def hide_token(value) -> None:
    """The examples show an invented check-in token, not the recorded one."""
    if isinstance(value, dict):
        if "checkin_token" in value:
            value["checkin_token"] = TOKEN
        for child in value.values():
            hide_token(child)


def call(method: str, path: str, body: dict | None = None):
    """Send one request; stop at the first error, so no wrong example is recorded."""
    data = None if body is None else json.dumps(body).encode()
    request = Request(base + path, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with opener.open(request) as response:
            text = response.read()
    except HTTPError as error:
        sys.exit(f"{method} {path}: {error.code} {error.read().decode()}")
    return json.loads(text) if text else None


def record(method: str, template: str, path: str, body: dict | None = None):
    """Call an operation and keep its request body and its shortened answer."""
    answer = call(method, path, body)
    example: dict = {}
    if body is not None:
        example["request"] = body
    if answer is not None:
        example["response"] = shorten(answer)
        if "checkin_token" in str(answer):
            hide_token(example["response"])
    examples[f"{method} {template}"] = example
    return answer


def account() -> None:
    record("GET", "/health", "/health")
    record("POST", "/auth/login", "/api/v1/auth/login", {"email": EMAIL, "password": PASSWORD})
    record("GET", "/auth/me", "/api/v1/auth/me")
    new = "a new long password"
    record(
        "PUT",
        "/auth/me/password",
        "/api/v1/auth/me/password",
        {"current_password": PASSWORD, "new_password": new},
    )
    call("PUT", "/api/v1/auth/me/password", {"current_password": new, "new_password": PASSWORD})
    record("PATCH", "/auth/me", "/api/v1/auth/me", {"display_name": "Laura"})


def library() -> None:
    record("GET", "/exercises", "/api/v1/exercises?body_area_id=9&mode=static&limit=2")
    record("GET", "/exercises/{exercise_id}", "/api/v1/exercises/1")
    record("GET", "/families", "/api/v1/families")
    record("GET", "/body-areas", "/api/v1/body-areas")


def plans() -> None:
    plan = record("POST", "/plans", "/api/v1/plans", {"title": "Morning flow", "target_duration_min": 30})
    one = f"/api/v1/plans/{plan['id']}"
    plan = record(
        "POST",
        "/plans/{plan_id}/items",
        f"{one}/items",
        {"exercise_id": 2, "phase": "warm_up", "reps_count": 10},
    )
    item = f"{one}/items/{plan['items'][0]['id']}"
    record("PATCH", "/plans/{plan_id}/items/{item_id}", item, {"reps_count": 12})
    record("PATCH", "/plans/{plan_id}", one, {"target_duration_min": 35})
    record("GET", "/plans/{plan_id}", one)
    record("GET", "/plans/{plan_id}/check", f"{one}/check")
    record("POST", "/plans/{plan_id}/finish", f"{one}/finish", {"confirm_warnings": True})
    record("DELETE", "/plans/{plan_id}/items/{item_id}", item)
    record("POST", "/plans/{plan_id}/copies", "/api/v1/plans/1/copies", {"title": "Hips and hamstrings v2"})
    record("GET", "/plans", "/api/v1/plans?limit=2")


def one_class() -> None:
    """One class from the session to its end: the main process of the platform."""
    start = (datetime.now(UTC) + timedelta(days=7)).replace(hour=16, minute=0, second=0, microsecond=0)
    new = {"plan_id": 1, "group_name": "Evening flow", "starts_at": start.isoformat()}
    unused = call("POST", "/api/v1/sessions", new)
    record("DELETE", "/sessions/{session_id}", f"/api/v1/sessions/{unused['id']}")

    session = record("POST", "/sessions", "/api/v1/sessions", new)
    one = f"/api/v1/sessions/{session['id']}"
    later = (start + timedelta(minutes=30)).isoformat()
    record("PATCH", "/sessions/{session_id}", one, {"starts_at": later})
    record("GET", "/sessions/groups", "/api/v1/sessions/groups")

    form = f"/api/v1/checkin/{session['checkin_token']}"
    record("GET", "/checkin/{token}", form)
    knee = {"energy": "normal", "poor_sleep": False, "discomfort": [9], "language": "en"}
    fine = {"energy": "normal", "poor_sleep": False, "discomfort": [], "language": "en"}
    record("POST", "/checkin/{token}", form, knee)
    for answer in (knee, knee, fine, fine):
        call("POST", form, answer)
    record("GET", "/sessions/{session_id}/checkins/count", f"{one}/checkins/count")

    record("POST", "/sessions/{session_id}/close", f"{one}/close", {"participants_present": 6})
    record("GET", "/sessions/{session_id}", one)
    record("GET", "/sessions/{session_id}/checkins/summary", f"{one}/checkins/summary")
    cards = record("GET", "/sessions/{session_id}/recommendations", f"{one}/recommendations")["items"]
    decision = "/sessions/{session_id}/recommendations/{recommendation_id}/decision"
    first = f"{one}/recommendations/{cards[0]['id']}/decision"
    record("POST", decision, first, {"decision": "accepted"})
    record("DELETE", decision, first)
    for card in cards:
        call("POST", f"{one}/recommendations/{card['id']}/decision", {"decision": "accepted"})
    record(
        "POST",
        "/sessions/{session_id}/finish-preparation",
        f"{one}/finish-preparation",
        {"recommendation_set": "rules", "confirm_warnings": False},
    )
    record("GET", "/sessions/{session_id}/plan", f"{one}/plan")
    record("POST", "/sessions/{session_id}/finish", f"{one}/finish", {})
    record("GET", "/sessions", "/api/v1/sessions?limit=2")


def groups() -> None:
    record("GET", "/groups", "/api/v1/groups?limit=2")
    record("GET", "/groups/summary", "/api/v1/groups/summary?group_name=Evening%20flow")
    record("GET", "/groups/sessions", "/api/v1/groups/sessions?group_name=Evening%20flow")


def main() -> None:
    global base
    if len(sys.argv) != 2:
        sys.exit("usage: python scripts/record_api_examples.py http://localhost:<port>")
    base = sys.argv[1].rstrip("/")
    for part in (account, library, plans, one_class, groups):
        part()
    record("POST", "/auth/logout", "/api/v1/auth/logout")
    known = json.loads(TARGET.read_text(encoding="utf-8")) if TARGET.exists() else {}
    kept = {name: example for name, example in known.items() if name not in examples}
    text = json.dumps({**examples, **kept}, indent=2, ensure_ascii=False)
    TARGET.write_text(text + "\n", encoding="utf-8")
    print(f"written {TARGET}: {len(examples)} recorded, {len(kept)} kept")


if __name__ == "__main__":
    main()
