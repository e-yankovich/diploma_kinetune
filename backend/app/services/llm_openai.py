"""The language model of OpenAI for the agent (Responses API).

OpenAI keeps no conversation (`store=False`): every request carries the whole history, with the
reasoning of the model as encrypted items that we send back unchanged. The log gets the number of
tokens and the kind of an error, never the texts.
"""

import json
import logging
from collections.abc import Sequence
from typing import Any

from openai import APIStatusError, AsyncOpenAI, OpenAIError

from app.services.llm import LlmError, ToolCall, ToolResult, ToolSpec

logger = logging.getLogger("kinetune.llm")

REQUEST_TIMEOUT_SEC = 30.0  # the time limit of the whole run is in the agent
MAX_RETRIES = 2  # by the library: connection errors, 408, 409, 429 and 5xx
MAX_OUTPUT_TOKENS = 25_000  # the reasoning of the model counts too


def _arguments(text: str) -> Any:
    try:
        return json.loads(text)
    except ValueError:
        return text  # not a JSON object: the agent refuses it and the model can correct it


class OpenAiConversation:
    def __init__(
        self, client: AsyncOpenAI, model: str, effort: str, instructions: str, tools: Sequence[ToolSpec]
    ) -> None:
        self._client = client
        self._history: list[Any] = []
        self._request: dict[str, Any] = {
            "model": model,
            "instructions": instructions,
            "tools": [
                {
                    "type": "function",
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                    # the strict mode does not know every keyword of our schemas; the agent
                    # validates all arguments itself
                    "strict": False,
                }
                for t in tools
            ],
            "tool_choice": "required",
            "reasoning": {"effort": effort},
            "max_output_tokens": MAX_OUTPUT_TOKENS,
            "store": False,
        }

    async def send(self, message: str | Sequence[ToolResult]) -> list[ToolCall]:
        if isinstance(message, str):
            self._history.append({"role": "user", "content": message})
        else:
            self._history += [
                {"type": "function_call_output", "call_id": r.call_id, "output": r.content} for r in message
            ]
        try:
            response = await self._client.responses.create(input=self._history, **self._request)
        except APIStatusError as error:
            # "from None": the answer of the provider can repeat parts of the request
            raise LlmError(f"OpenAI answered {error.status_code} ({error.code})") from None
        except (OpenAIError, ValueError) as error:
            raise LlmError(f"OpenAI request failed: {type(error).__name__}") from None
        if response.usage:
            logger.info(
                "model answer",
                extra={
                    "model": response.model,
                    "input_tokens": response.usage.input_tokens,
                    "cached_tokens": response.usage.input_tokens_details.cached_tokens,
                    "output_tokens": response.usage.output_tokens,
                },
            )
        if response.status != "completed":
            details, failure = response.incomplete_details, response.error
            reason = details.reason if details else failure.code if failure else "no reason given"
            raise LlmError(f"OpenAI answer is {response.status} ({reason})")
        self._history += [item.to_dict() for item in response.output]
        return [
            ToolCall(item.call_id, item.name, _arguments(item.arguments))
            for item in response.output
            if item.type == "function_call"
        ]


class OpenAiClient:
    def __init__(self, api_key: str, model: str, effort: str, *, http_client: Any = None) -> None:
        self.model = model
        self._effort = effort
        self._client = AsyncOpenAI(
            api_key=api_key, timeout=REQUEST_TIMEOUT_SEC, max_retries=MAX_RETRIES, http_client=http_client
        )

    def start(self, instructions: str, tools: Sequence[ToolSpec]) -> OpenAiConversation:
        return OpenAiConversation(self._client, self.model, self._effort, instructions, tools)

    async def close(self) -> None:
        await self._client.close()
