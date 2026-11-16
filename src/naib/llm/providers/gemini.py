"""Google Gemini provider (google-genai SDK).

Only translation lives here: neutral messages -> Gemini ``Content`` objects and back.
The raw model turn is kept in ``provider_raw`` and replayed verbatim on the next call,
because Gemini attaches thought signatures to function calls and rejects a conversation
whose earlier function calls come back without them.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Sequence
from typing import Any

from google import genai
from google.genai import errors, types

from naib.llm.adapter import (
    LLMRateLimitError,
    LLMRequestError,
    LLMResponse,
    Message,
    ToolCallRequest,
    ToolSchema,
    Usage,
)

_RETRY_RE = re.compile(r"retry in ([0-9.]+)s|'retryDelay': '([0-9.]+)s'")
_DROP_KEYS = {"title", "default", "additionalProperties"}


def to_gemini_schema(schema: Any, defs: dict[str, Any] | None = None) -> Any:
    """Inline ``$ref``s and drop keywords Gemini function declarations do not accept."""
    if isinstance(schema, list):
        return [to_gemini_schema(item, defs) for item in schema]
    if not isinstance(schema, dict):
        return schema
    defs = schema.get("$defs", defs) or {}
    if "$ref" in schema:
        return to_gemini_schema(defs[schema["$ref"].rsplit("/", 1)[-1]], defs)
    if "anyOf" in schema:
        options = [option for option in schema["anyOf"] if option.get("type") != "null"]
        if len(options) == 1:
            merged = {**to_gemini_schema(options[0], defs), "nullable": True}
            if "description" in schema:
                merged["description"] = schema["description"]
            return merged
    return {
        key: (
            {name: to_gemini_schema(value, defs) for name, value in item.items()}
            if key == "properties"
            else to_gemini_schema(item, defs)
        )
        for key, item in schema.items()
        if key not in _DROP_KEYS and key != "$defs"
    }


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str,
        model: str,
        temperature: float = 0.0,
        min_interval: float = 0.0,
        use_vertex: bool = False,
    ) -> None:
        self.model = model
        self.temperature = temperature
        # use_vertex: the key belongs to Vertex AI express mode, not the Gemini Developer API.
        self._client = (
            genai.Client(vertexai=True, api_key=api_key)
            if use_vertex
            else genai.Client(api_key=api_key)
        )
        self._min_interval = min_interval
        self._last_call = 0.0
        self._lock = threading.Lock()

    def _pace(self) -> None:
        """Keep at least ``min_interval`` seconds between requests (free-tier rate limits)."""
        with self._lock:
            wait = self._last_call + self._min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last_call = time.monotonic()

    @staticmethod
    def _contents(messages: Sequence[Message]) -> tuple[str, list[Any]]:
        system: list[str] = []
        contents: list[Any] = []
        for message in messages:
            role = message["role"]
            if role == "system":
                system.append(message["content"])
            elif role == "user":
                contents.append(
                    types.Content(role="user", parts=[types.Part(text=message["content"])])
                )
            elif role == "assistant":
                if message.get("provider_raw"):
                    replayed = types.Content.model_validate(message["provider_raw"])
                    # An empty model turn (no text, no call) is rejected by the API: drop it.
                    if replayed.parts:
                        contents.append(replayed)
                    continue
                parts = [types.Part(text=message["content"])] if message.get("content") else []
                parts += [
                    types.Part.from_function_call(name=call["name"], args=call["arguments"])
                    for call in message.get("tool_calls", [])
                ]
                if parts:
                    contents.append(types.Content(role="model", parts=parts))
            elif role == "tool":
                part = types.Part.from_function_response(
                    name=message["name"], response={"result": json.loads(message["content"])}
                )
                # Consecutive tool results answer one model turn and travel in one Content.
                if (
                    contents
                    and contents[-1].role == "user"
                    and contents[-1].parts
                    and all(p.function_response is not None for p in contents[-1].parts)
                ):
                    contents[-1].parts.append(part)
                else:
                    contents.append(types.Content(role="user", parts=[part]))
        return "\n\n".join(system), contents

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], max_tokens: int
    ) -> LLMResponse:
        system, contents = self._contents(messages)
        declarations = [
            types.FunctionDeclaration(
                name=tool["name"],
                description=tool["description"],
                parameters_json_schema=to_gemini_schema(tool["parameters"]),
            )
            for tool in tools
        ]
        config = types.GenerateContentConfig(
            system_instruction=system or None,
            temperature=self.temperature,
            max_output_tokens=max_tokens,
            tools=[types.Tool(function_declarations=declarations)] if declarations else None,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        self._pace()
        try:
            response = self._client.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except errors.APIError as error:
            code = getattr(error, "code", None)
            if code == 429 or (isinstance(code, int) and code >= 500):
                match = _RETRY_RE.search(str(error))
                delay = float(next(g for g in match.groups() if g)) + 1.0 if match else None
                raise LLMRateLimitError(f"gemini {code}", retry_after=delay) from error
            raise LLMRequestError(f"gemini {code}: {getattr(error, 'message', '')}") from error

        candidate = response.candidates[0] if response.candidates else None
        content = candidate.content if candidate and candidate.content else None
        parts = (content.parts if content else None) or []
        calls = [
            ToolCallRequest(
                id=f"call_{index}",
                name=part.function_call.name or "",
                arguments=dict(part.function_call.args or {}),
            )
            for index, part in enumerate(parts)
            if part.function_call is not None
        ]
        text = "".join(part.text for part in parts if part.text and not part.thought)
        usage = response.usage_metadata
        output = (
            (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0) if usage else 0
        )
        return LLMResponse(
            text=text,
            tool_calls=calls,
            usage=Usage((usage.prompt_token_count or 0) if usage else 0, output),
            stop_reason=str(candidate.finish_reason.name)
            if candidate and candidate.finish_reason
            else "unknown",
            model=self.model,
            provider_raw=content.model_dump(mode="json", exclude_none=True) if content else None,
        )
