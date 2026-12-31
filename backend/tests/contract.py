"""Contract check: every answer of the API in the tests must match the OpenAPI document.

ContractClient replaces the test client, so each request of the API tests is also a contract
test: the operation and the status must be documented, and the body must fit the schema.
"""

import re
from functools import lru_cache

from fastapi.testclient import TestClient
from jsonschema import Draft202012Validator

from app.main import create_app

# not described per operation: unknown path or method, unexpected error (docs/api/reference/errors.md)
GENERAL_ERRORS = {404, 405, 500}


@lru_cache
def specification() -> dict:
    return create_app().openapi()


@lru_cache
def _paths() -> list[tuple[re.Pattern[str], str]]:
    # fixed paths first: /sessions/groups is not /sessions/{session_id}
    templates = sorted(specification()["paths"], key=lambda path: path.count("{"))
    return [(re.compile(re.sub(r"\{\w+\}", "[^/]+", path) + "$"), path) for path in templates]


def find_operation(method: str, path: str) -> dict | None:
    for pattern, template in _paths():
        if pattern.match(path):
            return specification()["paths"][template].get(method.lower())
    return None


def schema_errors(value: object, schema: dict) -> list[str]:
    # the references of a schema point into the components of the document
    root = {**schema, "components": specification()["components"]}
    found = Draft202012Validator(root).iter_errors(value)
    return [f"{'.'.join(str(p) for p in error.absolute_path) or 'body'}: {error.message}" for error in found]


def check_answer(method: str, path: str, status: int, body: object | None) -> None:
    """Raise AssertionError if the answer is not what the document promises."""
    name = f"{method.upper()} {path} -> {status}"
    operation = find_operation(method, path)
    if operation is None:
        assert status in GENERAL_ERRORS, f"{name}: the operation is not in the OpenAPI document"
        return
    documented = operation["responses"].get(str(status))
    if documented is None:
        assert status == 500, f"{name}: the status is not in the OpenAPI document"
        return
    content = documented.get("content")
    if content is None:
        assert body is None, f"{name}: the document promises no body"
        return
    errors = schema_errors(body, content["application/json"]["schema"])
    assert not errors, f"{name}: the body does not match the OpenAPI document: {errors}"


class ContractClient(TestClient):
    def request(self, method, url, **kwargs):
        response = super().request(method, url, **kwargs)
        path = response.request.url.path
        if path.startswith("/api/") or path == "/health":
            check_answer(method, path, response.status_code, response.json() if response.content else None)
        return response
