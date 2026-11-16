"""ask_lawyer: pause the run and ask the lawyer one clarifying question.

The tool computes nothing. It validates the question and returns ``pause=True``; the harness
then persists the run and waits for ``POST /runs/{id}/answer``.
"""

from __future__ import annotations

import re

from pydantic import Field

from naib.tools.base import ToolContext, ToolInput, ToolResult, error_result

_URL_RE = re.compile(r"(https?://|www\.)", re.IGNORECASE)

DESCRIPTION = """Pauses the task and asks the lawyer one short clarifying question.
Use when: a fact that changes the answer is missing (a date, the company type, whether an arbitration clause exists). Do not use when: the answer can be looked up with another tool, or to ask for approval.
Arguments: question — one specific question in Arabic, e.g. "ما تاريخ تبليغ الحكم الابتدائي؟"; options — optional list of 2-5 short answer choices.
Returns: the lawyer's answer as the tool result once the run is resumed.
Errors: links_not_allowed (a question must not contain a URL; rewrite it without one)."""


class Input(ToolInput):
    question: str = Field(min_length=5, max_length=400, description="One question in Arabic.")
    options: list[str] | None = Field(
        default=None, max_length=5, description="Optional short answer choices."
    )


def run(ctx: ToolContext, args: Input) -> ToolResult:
    texts = [args.question, *(args.options or [])]
    if any(_URL_RE.search(text) for text in texts):
        # A question to the lawyer never needs a link; a link here is a phishing vector
        # for text injected through a retrieved document.
        return error_result("links_not_allowed")
    return ToolResult(
        {"status": "waiting_for_lawyer", "question": args.question, "options": args.options or []},
        pause=True,
    )
