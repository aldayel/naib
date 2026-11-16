"""A scripted provider for tests and for the offline demo. It never touches the network.

A script is a list of steps, consumed one per ``complete`` call. Each step is one of:

- ``{"tool": name, "arguments": {...}}``  one tool call
- ``{"tools": [{"tool": ..., "arguments": ...}, ...]}``  several tool calls in one turn
- ``{"text": "..."}``  a plain text reply with no tool call
- ``{"error": "rate_limit" | "request"}``  raise the matching adapter error
- ``{"auto_finish": true}``  call ``finish`` quoting the first source of the latest tool
  result. This lets a fixed script produce a verifiable answer on any database.
- a Python callable ``(messages) -> step`` (tests only)

When the script is exhausted the provider keeps answering with ``auto_finish``. With no
script at all it follows ``default_policy``, which makes ``LLM_PROVIDER=fake`` a usable
offline demo and the backend of the UI tests.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from naib.llm.adapter import (
    LLMRateLimitError,
    LLMRequestError,
    LLMResponse,
    Message,
    ToolCallRequest,
    ToolSchema,
    Usage,
)

Step = dict[str, Any] | Callable[[Sequence[Message]], dict[str, Any]]
_SOURCE_RE = re.compile(r'<source id="([^"]+)">(.*?)</source>', re.DOTALL)


def first_sources(messages: Sequence[Message], limit: int = 2) -> list[tuple[str, str]]:
    """(source_id, text) pairs found in the most recent tool results, newest result first."""
    found: list[tuple[str, str]] = []
    for message in reversed(messages):
        if message["role"] not in ("tool", "user"):
            continue
        content = message["content"]
        decoded = (
            json.dumps(json.loads(content), ensure_ascii=False)
            if message["role"] == "tool"
            else content
        )
        for source_id, text in _SOURCE_RE.findall(decoded.replace(chr(92) + chr(34), chr(34))):
            if len(text.strip()) >= 40 and source_id not in dict(found):
                found.append((source_id, text.replace("\\n", " ").strip()))
        if len(found) >= limit:
            break
    return found[:limit]


def auto_finish_arguments(
    messages: Sequence[Message], tools: Sequence[ToolSchema]
) -> dict[str, Any]:
    """Build a ``finish`` call whose claims quote real retrieved text."""
    finish = next((tool for tool in tools if tool["name"] == "finish"), None)
    properties = finish["parameters"].get("properties", {}) if finish else {}
    claim_schema = json.dumps(properties.get("claims", {})) + json.dumps(
        finish["parameters"].get("$defs", {}) if finish else {}
    )
    sources = first_sources(messages)
    if not sources:
        return {
            "answer_type": "not_found",
            "summary_ar": "لم أجد في المصادر المتاحة ما يجيب عن السؤال.",
            "claims": [],
            "open_questions_ar": [],
        }
    claims = []
    for source_id, text in sources:
        claim: dict[str, Any] = {
            "text_ar": "ورد في المصدر المسترجع النص الآتي.",
            "citations": [{"source_id": source_id, "quote": " ".join(text.split()[:12])}],
        }
        if "BriefClaim" in claim_schema:
            claim["section"] = "laws" if source_id.startswith("L") else "precedents"
        claims.append(claim)
    return {
        "answer_type": "answer",
        "summary_ar": "إجابة تجريبية مبنية على المصادر المسترجعة (مزوّد اختباري).",
        "claims": claims,
        "open_questions_ar": [],
    }


ASK_MARKER = "[اسأل]"


def default_policy(messages: Sequence[Message], tools: Sequence[ToolSchema]) -> dict[str, Any]:
    """What the provider does with no script: a fixed, stateless research routine.

    It decides from the conversation alone, so it also works after a pause or for the next
    memo section: search the laws, search the judgments, optionally ask the lawyer (when the
    input contains ``[اسأل]``), then finish by quoting what was retrieved.
    """
    allowed = {tool["name"] for tool in tools}
    first = next((m["content"] for m in messages if m["role"] == "user"), "")
    query = (
        first.split("LAWYER POSITION:")[-1]
        .split("SECTION_REQUEST")[0]
        .replace(ASK_MARKER, "")
        .strip()[:200]
    )
    done = [m["name"] for m in messages if m["role"] == "tool"]
    if "search_law" in allowed and "search_law" not in done:
        return {"tool": "search_law", "arguments": {"query": query or "عقد", "k": 5}}
    if "search_judgments" in allowed and "search_judgments" not in done:
        return {"tool": "search_judgments", "arguments": {"query": query or "عقد", "k": 5}}
    if "ask_lawyer" in allowed and ASK_MARKER in first and "ask_lawyer" not in done:
        return {
            "tool": "ask_lawyer",
            "arguments": {
                "question": "هل يوجد شرط تحكيم في العقد محل النزاع؟",
                "options": ["نعم", "لا"],
            },
        }
    return {"auto_finish": True}


class FakeProvider:
    name = "fake"

    def __init__(self, script: Sequence[Step] = (), model: str = "fake-scripted") -> None:
        self.model = model
        self.temperature = 0.0
        self._script = list(script)
        self._scripted = bool(self._script)
        self.calls: list[list[Message]] = []
        self.tools_offered: list[list[ToolSchema]] = []

    @classmethod
    def from_file(cls, path: Path) -> FakeProvider:
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def complete(
        self, messages: Sequence[Message], tools: Sequence[ToolSchema], max_tokens: int
    ) -> LLMResponse:
        self.calls.append(list(messages))
        self.tools_offered.append(list(tools))
        if self._scripted:
            raw: Step = self._script.pop(0) if self._script else {"auto_finish": True}
        else:
            raw = default_policy(messages, tools)
        step = raw(messages) if callable(raw) else raw
        if step.get("error") == "rate_limit":
            raise LLMRateLimitError("scripted rate limit", retry_after=0.0)
        if step.get("error") == "request":
            raise LLMRequestError("scripted invalid request")
        if step.get("auto_finish"):
            step = {"tool": "finish", "arguments": auto_finish_arguments(messages, tools)}
        wanted = step.get("tools") or ([step] if "tool" in step else [])
        calls = [
            ToolCallRequest(
                f"call_{len(self.calls)}_{index}", item["tool"], item.get("arguments", {})
            )
            for index, item in enumerate(wanted)
        ]
        usage = step.get("usage", {"input_tokens": 100, "output_tokens": 20})
        return LLMResponse(
            text=step.get("text", ""),
            tool_calls=calls,
            usage=Usage(usage["input_tokens"], usage["output_tokens"]),
            stop_reason="tool_use" if calls else "end_turn",
            model=self.model,
        )
