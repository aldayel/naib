"""The fixed retrieve-then-answer workflow used as the comparison baseline.

Control flow is the ONLY difference from the agent: the code, not the model, decides what to
retrieve. It calls ``search_law(k=8)`` and ``search_judgments(k=8)`` once each with the raw
question, then makes one LLM call that must produce the same answer schema, which then goes
through the same citation gate (including the same single repair round, in which the model
can only re-quote what was already retrieved).
"""

from __future__ import annotations

import json
from typing import Any

from naib.agent.harness import Harness
from naib.agent.prompts import load_prompt, use_case_instructions
from naib.store.models import Run

BASELINE_K = 8


def question_text(use_case: str, payload: dict[str, Any]) -> str:
    if use_case == "UC-1":
        return str(payload["question"])
    return str(payload["facts"])


def run_baseline(harness: Harness, use_case: str, payload: dict[str, Any]) -> Run:
    """Run the fixed workflow for UC-1 or UC-2 and return the finished run."""
    if use_case not in ("UC-1", "UC-2"):
        raise ValueError("the baseline covers UC-1 and UC-2 only")

    def prepare(run: Run, state: dict[str, Any]) -> None:
        # run.input is the payload after the harness removed direct identifiers from it.
        question = question_text(use_case, run.input)
        query = question[:500]
        laws = harness.call_tool(run, state, "search_law", {"query": query, "k": BASELINE_K})
        judgments = harness.call_tool(
            run, state, "search_judgments", {"query": query, "k": BASELINE_K}
        )
        sources = json.dumps(
            {"laws": laws.payload, "judgments": judgments.payload}, ensure_ascii=False, indent=1
        )
        prompt = (
            load_prompt("baseline")
            .replace("{USE_CASE_INSTRUCTIONS}", use_case_instructions(use_case))
            .replace("{question}", question)
            .replace("{sources}", sources)
        )
        state["messages"] = [{"role": "user", "content": prompt}]

    return harness.start_prepared(use_case, payload, "baseline", prepare)
