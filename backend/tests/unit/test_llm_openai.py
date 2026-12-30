"""The OpenAI adapter against a fake transport: no request leaves the machine."""

import asyncio
import json
import logging

import httpx2
import pytest

from app.services.llm import LlmError, ToolResult, ToolSpec
from app.services.llm_openai import OpenAiClient

TOOL = ToolSpec("get_class_plan", "The plan", {"type": "object", "properties": {}})
REASONING = {"id": "rs_1", "type": "reasoning", "summary": [], "encrypted_content": "abc"}


def call(arguments: str = "{}", call_id: str = "call_1") -> dict:
    return {
        "id": f"fc_{call_id}",
        "type": "function_call",
        "call_id": call_id,
        "name": TOOL.name,
        "arguments": arguments,
        "status": "completed",
    }


def answer(*output: dict, **changes) -> dict:
    return {
        "id": "resp_1",
        "object": "response",
        "created_at": 0,
        "model": "test-model",
        "status": "completed",
        "output": list(output),
        "parallel_tool_calls": True,
        "tool_choice": "required",
        "tools": [],
        "usage": {
            "input_tokens": 100,
            "input_tokens_details": {"cached_tokens": 40, "cache_write_tokens": 0},
            "output_tokens": 20,
            "output_tokens_details": {"reasoning_tokens": 5},
            "total_tokens": 120,
        },
        **changes,
    }


class Provider:
    """Answers with the given bodies in order: a dict is a 200, a pair is (status, body)."""

    def __init__(self, *answers) -> None:
        self.answers, self.requests = list(answers), []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        found = self.answers.pop(0)
        if isinstance(found, Exception):
            raise found
        status, body = found if isinstance(found, tuple) else (200, found)
        return httpx2.Response(status, json=body, headers={"retry-after-ms": "1"})

    def talk(self, *messages) -> list:
        async def run() -> list:
            http = httpx2.AsyncClient(transport=httpx2.MockTransport(self))
            client = OpenAiClient("test-key", "test-model", "low", http_client=http)
            conversation = client.start("Be brief", [TOOL])
            try:
                return [await conversation.send(m) for m in messages]
            finally:
                await client.close()

        return asyncio.run(run())


def test_the_request_has_the_tools_and_is_not_stored():
    provider = Provider(answer(call()))
    provider.talk("Hello")
    request = provider.requests[0]
    assert request["model"] == "test-model" and request["instructions"] == "Be brief"
    assert request["store"] is False and request["reasoning"] == {"effort": "low"}
    assert request["tool_choice"] == "required"
    assert request["input"] == [{"role": "user", "content": "Hello"}]
    assert request["tools"] == [
        {
            "type": "function",
            "name": TOOL.name,
            "description": TOOL.description,
            "parameters": TOOL.parameters,
            "strict": False,
        }
    ]


def test_the_history_goes_back_in_order_with_the_reasoning():
    provider = Provider(answer(REASONING, call('{"place_id": 1}')), answer(call(call_id="call_2")))
    first, second = provider.talk("Hello", [ToolResult("call_1", '{"ok": true}')])
    assert (first[0].id, first[0].name, first[0].arguments) == ("call_1", TOOL.name, {"place_id": 1})
    assert second[0].id == "call_2"
    history = provider.requests[1]["input"]
    assert [i.get("type", "message") for i in history] == [
        "message",
        "reasoning",
        "function_call",
        "function_call_output",
    ]
    assert history[1]["encrypted_content"] == "abc"
    assert history[3] == {"type": "function_call_output", "call_id": "call_1", "output": '{"ok": true}'}


def test_arguments_that_are_no_json_go_to_the_agent_as_text():
    [[found]] = Provider(answer(call('{"place_id": '))).talk("Hello")
    assert found.arguments == '{"place_id": '


def test_a_short_failure_is_tried_again():
    provider = Provider((503, {"error": {"message": "busy"}}), answer(call()))
    [[found]] = provider.talk("Hello")
    assert found.id == "call_1" and len(provider.requests) == 2


@pytest.mark.parametrize(
    ("answers", "message"),
    [
        ([(401, {"error": {"message": "secret text", "code": "invalid_api_key"}})], "401"),
        ([(429, {"error": {"message": "secret text", "code": "credit"}})] * 3, "429"),
        ([httpx2.ConnectError("secret text")] * 3, "APIConnectionError"),
        ([answer(status="incomplete", incomplete_details={"reason": "max_output_tokens"})], "max_output"),
        ([answer(status="failed", error={"code": "server_error", "message": "secret text"})], "server_error"),
    ],
)
def test_failures_become_one_error_without_the_text_of_the_provider(answers, message):
    with pytest.raises(LlmError, match=message) as caught:
        Provider(*answers).talk("Hello")
    assert "secret text" not in str(caught.value) and (
        caught.value.__suppress_context__ or caught.value.__context__ is None
    )


def test_the_log_has_the_tokens_but_no_texts(caplog):
    with caplog.at_level(logging.INFO, logger="kinetune.llm"):
        Provider(answer(call())).talk("A private wish")
    [record] = [r for r in caplog.records if r.name == "kinetune.llm"]
    assert (record.input_tokens, record.cached_tokens, record.output_tokens) == (100, 40, 20)
    assert "private" not in str(record.__dict__)
