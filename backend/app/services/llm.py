"""The language model as the agent sees it: a conversation in which the model calls tools.

No provider here. An adapter implements `LlmClient` for one provider and keeps that provider's
message format and history to itself, so another provider means another adapter and nothing else.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol


class LlmError(Exception):
    """The provider failed, refused or sent something that cannot be read."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON schema of the arguments


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: Any  # parsed JSON, not validated yet


@dataclass(frozen=True)
class ToolResult:
    call_id: str
    content: str  # JSON text
    is_error: bool = False


class LlmConversation(Protocol):
    async def send(self, message: str | Sequence[ToolResult]) -> list[ToolCall]:
        """Send a text or the results of all tools just called; the answer is the next tool
        calls (empty = the model wrote only text). Raises LlmError."""
        ...


class LlmClient(Protocol):
    model: str

    def start(self, instructions: str, tools: Sequence[ToolSpec]) -> LlmConversation: ...
