# mypy: disable-error-code="index,union-attr,arg-type,attr-defined,operator,no-any-return,no-untyped-call,unused-ignore"
"""LLM adapter, providers, tool registry and the generated tool schemas."""

import json
from pathlib import Path
from typing import Any

import pytest

from naib.agent.prompts import load_prompt, system_prompt, use_case_instructions
from naib.agent.schemas import ANSWER_MODELS, finish_schema
from naib.llm.adapter import (
    LLMRateLimitError,
    LLMRequestError,
    LLMResponse,
    Usage,
    complete_with_retry,
)
from naib.llm.providers.fake import FakeProvider, auto_finish_arguments, default_policy
from naib.llm.providers.gemini import GeminiProvider, to_gemini_schema
from naib.tools.base import ToolContext, bound_results, snippet, wrap_source
from naib.tools.registry import TOOLS, execute, tool_schemas

ROOT = Path(__file__).parents[2]
CTX = ToolContext(session=None, aliases=None)  # type: ignore[arg-type]
SEVEN = {
    "search_law",
    "get_article",
    "search_judgments",
    "get_judgment",
    "judgments_citing",
    "compute_deadline",
    "ask_lawyer",
}


# ---- adapter ------------------------------------------------------------------------
@pytest.mark.unit
def test_rate_limits_are_retried_with_backoff() -> None:
    provider = FakeProvider([{"error": "rate_limit"}, {"error": "rate_limit"}, {"text": "ok"}])
    waits: list[float] = []

    response = complete_with_retry(provider, [], [], 100, base_delay=2.0, sleep=waits.append)

    assert response.text == "ok" and len(provider.calls) == 3
    assert waits == [2.0, 4.0]


@pytest.mark.unit
def test_retry_gives_up_after_max_attempts() -> None:
    provider = FakeProvider([{"error": "rate_limit"}] * 3)

    with pytest.raises(LLMRateLimitError):
        complete_with_retry(provider, [], [], 100, max_attempts=3, sleep=lambda _: None)
    assert len(provider.calls) == 3


@pytest.mark.unit
def test_invalid_requests_are_never_retried() -> None:
    provider = FakeProvider([{"error": "request"}, {"text": "never reached"}])

    with pytest.raises(LLMRequestError):
        complete_with_retry(provider, [], [], 100, sleep=lambda _: None)
    assert len(provider.calls) == 1


@pytest.mark.unit
def test_response_becomes_an_assistant_message() -> None:
    provider = FakeProvider([{"tool": "search_law", "arguments": {"query": "شيك"}}])

    message = provider.complete([], [], 100).as_message()

    assert message["role"] == "assistant"
    assert message["tool_calls"] == [
        {"id": "call_1_0", "name": "search_law", "arguments": {"query": "شيك"}}
    ]
    assert "provider_raw" not in message
    assert LLMResponse("", [], Usage(3, 4), "end", "m").usage.total == 7


# ---- fake provider ------------------------------------------------------------------
def _tool_result(text: str) -> dict[str, Any]:
    payload = {"results": [{"source_id": "L5", "text": wrap_source("L5", text)}]}
    return {
        "role": "tool",
        "name": "search_law",
        "tool_call_id": "c",
        "content": json.dumps(payload, ensure_ascii=False),
    }


@pytest.mark.unit
def test_auto_finish_quotes_retrieved_text() -> None:
    text = "لا يجوز لغير السعوديين سواء بصفة أشخاص طبيعيين أو معنويين أن يكونوا وكلاء تجاريين في المملكة"
    arguments = auto_finish_arguments([_tool_result(text)], [finish_schema("UC-1")])

    citation = arguments["claims"][0]["citations"][0]
    assert citation["source_id"] == "L5" and citation["quote"] in text
    ANSWER_MODELS["UC-1"].model_validate(arguments)


@pytest.mark.unit
def test_auto_finish_without_sources_says_not_found() -> None:
    assert auto_finish_arguments([], [finish_schema("UC-1")])["answer_type"] == "not_found"


@pytest.mark.unit
def test_auto_finish_fills_the_brief_section() -> None:
    arguments = auto_finish_arguments([_tool_result("نص طويل " * 12)], [finish_schema("UC-2")])

    ANSWER_MODELS["UC-2"].model_validate(arguments)
    assert arguments["claims"][0]["section"] == "laws"


@pytest.mark.unit
def test_default_policy_is_search_search_ask_finish() -> None:
    tools = [*tool_schemas(), finish_schema("UC-1")]
    user = {"role": "user", "content": "[اسأل] نزاع توريد"}
    done = lambda name: {"role": "tool", "name": name, "tool_call_id": "c", "content": "{}"}  # noqa: E731

    assert default_policy([user], tools)["tool"] == "search_law"
    assert default_policy([user, done("search_law")], tools)["tool"] == "search_judgments"
    assert (
        default_policy([user, done("search_law"), done("search_judgments")], tools)["tool"]
        == "ask_lawyer"
    )
    after = [user, done("search_law"), done("search_judgments"), done("ask_lawyer")]
    assert default_policy(after, tools) == {"auto_finish": True}
    assert default_policy([user], [finish_schema("UC-1")]) == {"auto_finish": True}


# ---- gemini translation (no network) -------------------------------------------------
@pytest.mark.unit
def test_gemini_schema_inlines_refs_and_drops_unsupported_keys() -> None:
    schema = to_gemini_schema(finish_schema("UC-2")["parameters"])
    text = json.dumps(schema)

    assert "$ref" not in text and "$defs" not in text and "additionalProperties" not in text
    claim = schema["properties"]["claims"]["items"]
    assert claim["properties"]["citations"]["items"]["properties"]["quote"]["type"] == "string"
    assert "facts" in claim["properties"]["section"]["enum"]


@pytest.mark.unit
def test_gemini_schema_turns_optional_fields_into_nullable() -> None:
    schema = to_gemini_schema(TOOLS["search_law"].schema()["parameters"])

    assert schema["properties"]["law"]["type"] == "string"
    assert schema["properties"]["law"]["nullable"] is True
    assert schema["required"] == ["query"]


@pytest.mark.unit
def test_gemini_messages_keep_tool_results_of_one_turn_together() -> None:
    messages = [
        {"role": "system", "content": "قواعد"},
        {"role": "user", "content": "سؤال"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"id": "a", "name": "search_law", "arguments": {"query": "x"}},
                {"id": "b", "name": "get_article", "arguments": {"law": "y", "number": 1}},
            ],
        },
        {"role": "tool", "tool_call_id": "a", "name": "search_law", "content": '{"results": []}'},
        {
            "role": "tool",
            "tool_call_id": "b",
            "name": "get_article",
            "content": '{"error": "law_not_found"}',
        },
    ]

    system, contents = GeminiProvider._contents(messages)

    assert system == "قواعد"
    assert [content.role for content in contents] == ["user", "model", "user"]
    assert [part.function_call.name for part in contents[1].parts] == ["search_law", "get_article"]
    assert contents[2].parts[1].function_response.response == {"result": {"error": "law_not_found"}}


# ---- registry and schemas ------------------------------------------------------------
@pytest.mark.unit
def test_allow_list_is_exactly_the_seven_tools() -> None:
    assert set(TOOLS) == SEVEN
    assert "finish" not in TOOLS


@pytest.mark.unit
def test_unknown_tool_and_bad_arguments_are_structured_errors() -> None:
    unknown = execute(CTX, "run_sql", {"query": "drop table"})
    extra = execute(CTX, "search_law", {"query": "شيك", "sql": "1=1"})
    wrong = execute(CTX, "get_article", {"law": "نظام الشركات", "number": "الخامسة"})

    assert unknown.error == "unknown_tool" and unknown.payload["allowed"] == sorted(SEVEN)
    assert extra.error == "invalid_arguments" and extra.payload["problems"][0]["field"] == "sql"
    assert wrong.error == "invalid_arguments"


@pytest.mark.unit
def test_every_description_follows_the_template() -> None:
    for tool in TOOLS.values():
        for marker in ("Use when:", "Do not use when:", "Arguments:", "Returns:", "Errors:"):
            assert marker in tool.description, (tool.name, marker)


@pytest.mark.unit
def test_tools_json_is_generated_and_up_to_date() -> None:
    stored = json.loads((ROOT / "prompts" / "tools.v1.json").read_text(encoding="utf-8"))

    assert stored["tools"] == tool_schemas()
    assert stored["finish"] == {name: finish_schema(name) for name in ANSWER_MODELS}


@pytest.mark.unit
def test_snippet_and_result_budget_flag_truncation() -> None:
    text, cut = snippet("كلمة " * 400, limit=100)
    kept, truncated = bound_results([{"text": "x" * 600}] * 5, budget=1500)

    assert cut and len(text) <= 100 and not text.endswith(" ")
    assert snippet("قصير") == ("قصير", False)
    assert len(kept) == 2 and truncated is True
    assert bound_results([{"text": "x" * 5000}], budget=10) == ([{"text": "x" * 5000}], False)


# ---- prompts -------------------------------------------------------------------------
@pytest.mark.unit
def test_prompts_load_by_version_without_their_header() -> None:
    system = system_prompt("UC-2", 12)

    assert system.startswith("You are Naib") and "<!--" not in system
    assert "at most 12 tools" in system and "{TOOL_CALL_BUDGET}" not in system
    assert "case-intake brief" in system and "UC-3:" not in system
    assert use_case_instructions("UC-1").startswith("UC-1:")
    assert "{FAILED_CLAIMS}" in load_prompt("citation_repair")
    assert "{question}" in load_prompt("baseline") and "{sources}" in load_prompt("baseline")


@pytest.mark.unit
def test_agent_and_baseline_share_the_evidence_sentence() -> None:
    sentence = "A quote is one contiguous span of 5 to 30 words from inside that tag"
    agent = " ".join(load_prompt("agent_system").split())
    baseline = " ".join(load_prompt("baseline").split())

    assert sentence in agent and sentence in baseline
