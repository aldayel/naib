"""One interface for every LLM provider.

``complete(messages, tools, max_tokens)`` takes provider-neutral messages and tool
declarations and returns an ``LLMResponse``. Providers live in ``naib.llm.providers``.

Message format (plain dicts, so a paused run can be stored as JSON):

    {"role": "system", "content": str}
    {"role": "user", "content": str}
    {"role": "assistant", "content": str, "tool_calls": [{"id", "name", "arguments"}],
     "provider_raw": optional provider data that must be replayed verbatim}
    {"role": "tool", "tool_call_id": str, "name": str, "content": str (JSON)}

Retries: only rate-limit and transient server errors are retried, with backoff. A request the
provider rejects as invalid (``LLMRequestError``) is never retried, because sending the same
bad request again cannot succeed.
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

Message = dict[str, Any]
ToolSchema = dict[str, Any]


class LLMError(Exception):
    """Base class of adapter errors."""


class LLMRateLimitError(LLMError):
    """The provider asked us to slow down (HTTP 429) or is temporarily unavailable (5xx)."""

    def __init__(self, message: str, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


class LLMRequestError(LLMError):
    """The provider rejected the request itself (HTTP 4xx other than 429). Not retried."""


@dataclass(frozen=True)
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    @property
    def total(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class LLMResponse:
    text: str
    tool_calls: list[ToolCallRequest]
    usage: Usage
    stop_reason: str
    model: str
    provider_raw: Any = field(default=None, compare=False)

    def as_message(self) -> Message:
        """The assistant message to append to the conversation."""
        message: Message = {
            "role": "assistant",
            "content": self.text,
            "tool_calls": [
                {"id": call.id, "name": call.name, "arguments": call.arguments}
                for call in self.tool_calls
            ],
        }
        if self.provider_raw is not None:
            message["provider_raw"] = self.provider_raw
        return message


class LLMProvider(Protocol):
    name: str
    model: str
    temperature: float

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], max_tokens: int
    ) -> LLMResponse: ...


def complete_with_retry(
    provider: LLMProvider,
    messages: Sequence[Message],
    tools: Sequence[ToolSchema],
    max_tokens: int,
    *,
    max_attempts: int = 5,
    base_delay: float = 2.0,
    max_delay: float = 65.0,
    sleep: Callable[[float], None] = time.sleep,
) -> LLMResponse:
    """Call the provider, backing off on rate limits; re-raise anything else at once."""
    for attempt in range(1, max_attempts + 1):
        try:
            return provider.complete(messages, tools, max_tokens)
        except LLMRateLimitError as error:
            if attempt == max_attempts:
                raise
            delay = error.retry_after or base_delay * 2 ** (attempt - 1)
            sleep(min(delay, max_delay))
    raise LLMError("unreachable")  # pragma: no cover
