"""The contract check itself, and the examples of the OpenAPI document."""

import pytest

from app.api.openapi import load_examples
from app.main import API_PREFIX
from tests.contract import check_answer, schema_errors, specification

OPERATIONS = [
    (f"{method.upper()} {path.removeprefix(API_PREFIX)}", operation)
    for path, operations in specification()["paths"].items()
    for method, operation in operations.items()
]


@pytest.mark.parametrize(("name", "operation"), OPERATIONS, ids=[name for name, _ in OPERATIONS])
class TestEveryOperation:
    def test_has_a_summary_and_a_description(self, name, operation):
        assert operation.get("summary") and operation.get("description")

    def test_examples_match_the_schemas(self, name, operation):
        success = next(answer for code, answer in operation["responses"].items() if code[0] == "2")
        described = [operation.get("requestBody"), success]
        for part in described:
            if not part or "content" not in part:
                continue
            content = part["content"]["application/json"]
            assert "example" in content, f"{name} has no example: run scripts/record_api_examples.py"
            assert schema_errors(content["example"], content["schema"]) == []


def test_every_recorded_example_belongs_to_an_operation():
    assert set(load_examples()) == {name for name, _ in OPERATIONS}


class TestCheckFindsDifferences:
    def test_right_answer_passes(self):
        check_answer("GET", "/health", 200, {"status": "ok"})

    def test_undocumented_status(self):
        with pytest.raises(AssertionError, match="status is not in"):
            check_answer("GET", "/health", 418, {})

    def test_undocumented_operation(self):
        with pytest.raises(AssertionError, match="operation is not in"):
            check_answer("GET", "/api/v1/new", 200, {})

    @pytest.mark.parametrize("body", [{"count": "3", "status": "open"}, {"count": 3}, None])
    def test_wrong_body(self, body):
        with pytest.raises(AssertionError, match="does not match"):
            check_answer("GET", "/api/v1/sessions/1/checkins/count", 200, body)

    def test_body_where_none_is_promised(self):
        with pytest.raises(AssertionError, match="promises no body"):
            check_answer("DELETE", "/api/v1/sessions/1", 204, {"id": 1})
