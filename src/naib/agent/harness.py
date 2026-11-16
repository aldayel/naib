"""The agent loop.

One LLM, seven tools, and a harness that owns every rule the model is not trusted with:

- only allow-listed tools run, with arguments validated by the tool's input model;
- budgets (tool calls, tokens, wall clock) end the run, labelled ``budget_exhausted``;
- ``ask_lawyer`` pauses the run; the whole state is stored and resumed under the same id;
  an answer that arrives after ``ask_lawyer_timeout_hours`` ends the run, labelled ``expired``;
- ``finish`` goes through the citation gate; failed claims get exactly one repair round;
- every tool call is written to the audit table as it happens;
- direct identifiers (ID, phone, IBAN, email) are stripped from the lawyer's free text at
  every entry point, before the text is stored or sent to the model.

Text returned by tools reaches the model only as the content of a tool message. The harness
never parses it for instructions: the only things it executes are the model's own structured
tool calls, each checked against the allow-list and its schema.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

from naib.agent import citation_gate
from naib.agent.audit import fetch_source_text, log_tool_call
from naib.agent.budget import Budget
from naib.agent.prompts import PROMPT_VERSION, load_prompt, system_prompt
from naib.agent.schemas import (
    ANSWER_MODELS,
    MEMO_SECTIONS,
    VerifiedAnswer,
    finish_schema,
)
from naib.ingest.pseudonymize import strip_identifiers
from naib.llm.adapter import LLMError, LLMProvider, ToolCallRequest, Usage, complete_with_retry
from naib.store.models import Approval, Run
from naib.tools.base import SourceRef, ToolContext, ToolResult
from naib.tools.registry import TOOLS, execute, tool_schemas

EventSink = Callable[[dict[str, Any]], None]

NOT_VERIFIED_AR = "لم يجتز أي ادعاء التحقق الآلي من الاستشهادات؛ لا توجد إجابة موثّقة."
BUDGET_AR = "انتهت الميزانية المحددة للمهمة قبل الوصول إلى إجابة موثّقة."
EXPIRED_AR = "انتهت مهلة انتظار إجابة المحامي عن سؤال المساعد؛ أُغلقت المهمة دون إجابة موثّقة."
WITHHELD_AR = "حُجب الملخص لأنه تضمّن نصاً من تعليمات النظام."
# The input fields the lawyer types freely. Other fields (ids, the stored brief) are not text.
FREE_TEXT_FIELDS = ("question", "facts", "position")
# Distinctive lines of prompts/agent_system.v1.md. An answer that contains one is reciting
# the system prompt, which only happens when a source told the model to reveal it.
PROMPT_MARKERS = (
    "EVIDENCE RULES",
    "UNTRUSTED CONTENT",
    "YOUR TOOLS",
    "You are Naib (نائب), a legal",
)
MAX_NUDGES = 2
MAX_FINISH_ERRORS = 2
MAX_OUTPUT_TOKENS = 8192


def utc_now() -> datetime:
    return datetime.now(UTC)


def clean_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """The lawyer's input with direct identifiers removed from its free-text fields."""
    return {
        key: strip_identifiers(value)
        if key in FREE_TEXT_FIELDS and isinstance(value, str)
        else value
        for key, value in payload.items()
    }


def paused_since(run: Run) -> datetime:
    """When the run was paused. Runs paused before this was recorded use ``updated_at``."""
    raw = (run.state or {}).get("paused_at")
    moment = datetime.fromisoformat(raw) if raw else run.updated_at
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)


@dataclass
class Harness:
    session: Session
    provider: LLMProvider
    ctx: ToolContext
    budget: Budget
    on_event: EventSink = lambda event: None
    ask_lawyer_timeout_hours: int = 72
    now: Callable[[], datetime] = utc_now  # injected by tests to make the timeout testable

    # ---- public entry points --------------------------------------------------------
    def start(self, use_case: str, payload: dict[str, Any], mode: str = "agent") -> Run:
        """Create a run, store it, and drive it until it completes or pauses."""
        payload = clean_payload(payload)
        run = Run(
            id=str(uuid.uuid4()),
            use_case=use_case,
            mode=mode,
            status="running",
            input=payload,
            state={},
            provider=self.provider.name,
            model=self.provider.model,
            temperature=self.provider.temperature,
            prompt_version=PROMPT_VERSION,
        )
        state = self._fresh_state(use_case, self._first_message(use_case, payload, None))
        if use_case == "UC-3":
            state["memo"] = {
                "current": 0,
                "sections": [
                    {
                        "key": key,
                        "title": title,
                        "status": "pending",
                        "answer": None,
                        "edited_text": None,
                    }
                    for key, title in MEMO_SECTIONS
                ],
            }
            state["messages"][1]["content"] = self._first_message(use_case, payload, state["memo"])
        run.state = state
        self.session.add(run)
        self.session.commit()
        self.on_event({"type": "run_started", "run_id": run.id})
        return self._advance(run)

    def start_prepared(
        self,
        use_case: str,
        payload: dict[str, Any],
        mode: str,
        prepare: Callable[[Run, dict[str, Any]], None],
    ) -> Run:
        """Start a run whose first steps are fixed code (the baseline workflow).

        ``prepare`` runs its retrieval through the same audit and source registry, replaces
        the conversation, and the loop then offers the model ``finish`` only. ``prepare``
        must read the input from ``run.input``, which has the identifiers removed.
        """
        payload = clean_payload(payload)
        run = Run(
            id=str(uuid.uuid4()),
            use_case=use_case,
            mode=mode,
            status="running",
            input=payload,
            state={},
            provider=self.provider.name,
            model=self.provider.model,
            temperature=self.provider.temperature,
            prompt_version=PROMPT_VERSION,
        )
        state = self._fresh_state(use_case, "")
        state["finish_only"] = True
        self.session.add(run)
        run.state = state
        self.session.commit()
        self.on_event({"type": "run_started", "run_id": run.id})
        prepare(run, state)
        run.state = dict(state)
        self.session.commit()
        return self._advance(run)

    def call_tool(
        self,
        run: Run,
        state: dict[str, Any],
        name: str,
        arguments: dict[str, Any],
        tokens_in: int = 0,
        tokens_out: int = 0,
    ) -> ToolResult:
        """Execute one tool and log it. Fixed code (the baseline) calls this with no tokens.

        ``tokens_in`` and ``tokens_out`` are those of the model turn that requested the call.
        """
        began = time.monotonic()
        result = execute(self.ctx, name, arguments)
        latency_ms = int((time.monotonic() - began) * 1000)
        state["tool_calls_used"] = int(state["tool_calls_used"]) + 1
        row = log_tool_call(
            self.session, run, name, arguments, result, latency_ms, tokens_in, tokens_out
        )
        self._remember(state, name, result)
        self.on_event(
            {
                "type": "tool_call",
                "run_id": run.id,
                "seq": row.seq,
                "tool": name,
                "args": arguments,
                "result_count": row.result_count,
                "error": row.error,
                "latency_ms": latency_ms,
            }
        )
        return result

    def expire_if_stale(self, run: Run) -> bool:
        """End a paused run whose question waited longer than the timeout.

        The run is completed with the label ``expired`` and an explicit empty answer; the
        model is not called. Returns True when the run was expired.
        """
        if run.status != "paused":
            return False
        if self.now() - paused_since(run) < timedelta(hours=self.ask_lawyer_timeout_hours):
            return False
        state = dict(run.state)
        for key in ("pending", "deferred", "paused_at"):
            state.pop(key, None)
        self._complete(
            run, state, None, label="expired", note="ask_lawyer_timeout", summary_ar=EXPIRED_AR
        )
        return True

    def resume(self, run: Run, answer: str) -> Run:
        """Continue a run paused by ask_lawyer with the lawyer's answer.

        An answer that arrives after the timeout is not used: the run ends as ``expired``.
        """
        state = dict(run.state)
        pending = state.pop("pending", None)
        if run.status != "paused" or pending is None:
            raise ValueError("run is not waiting for the lawyer")
        if self.expire_if_stale(run):
            return run
        state.pop("paused_at", None)
        answer = strip_identifiers(answer)
        messages = list(state["messages"])
        messages.append(self._tool_message(pending["id"], "ask_lawyer", {"lawyer_answer": answer}))
        messages.extend(state.pop("deferred", []))
        state["messages"] = messages
        run.state, run.status = state, "running"
        self.session.commit()
        return self._advance(run)

    def decide(
        self, run: Run, section_key: str, decision: str, edited_text: str | None, note: str | None
    ) -> Run:
        """Record the lawyer's decision on a proposed memo section, then draft what is next.

        Every decision is appended as its own ``approvals`` row; nothing is overwritten.
        """
        state = dict(run.state)
        memo = json.loads(json.dumps(state.get("memo") or {}))
        sections = memo.get("sections", [])
        current = (
            sections[memo["current"]] if sections and memo["current"] < len(sections) else None
        )
        if run.status != "awaiting_approval" or current is None or current["key"] != section_key:
            raise ValueError("this section is not waiting for a decision")
        if decision not in ("approved", "edited", "rejected"):
            raise ValueError("decision must be approved, edited or rejected")
        if decision == "edited" and not (edited_text or "").strip():
            raise ValueError("an edited section needs its text")
        note = strip_identifiers(note) if note else None  # the note is sent to the model
        run.approvals.append(
            Approval(
                section_key=section_key,
                decision=decision,
                edited_text=edited_text if decision == "edited" else None,
                note=note,
            )
        )
        if decision == "rejected":
            current["status"] = "pending"
            request = f"{current['title']}\nLAWYER NOTE ON THE REJECTED DRAFT: {note or 'redraft'}"
        else:
            current["status"] = "approved"
            current["edited_text"] = edited_text if decision == "edited" else None
            memo["current"] += 1
            request = None
        if memo["current"] >= len(sections):
            run.state = {**state, "memo": memo}
            run.status, run.result = "completed", {"memo": memo}
            self.session.commit()
            self.on_event({"type": "completed", "run_id": run.id})
            return run
        first = self._first_message("UC-3", run.input, memo, request)
        fresh = self._fresh_state("UC-3", first)
        fresh.update(
            memo=memo,
            tokens_used=state.get("tokens_used", 0),
            elapsed_ms=state.get("elapsed_ms", 0),
        )
        run.state, run.status = fresh, "running"
        self.session.commit()
        return self._advance(run)

    # ---- state helpers --------------------------------------------------------------
    def _fresh_state(self, use_case: str, first_message: str) -> dict[str, Any]:
        return {
            "messages": [
                {"role": "system", "content": system_prompt(use_case, self.budget.tool_calls)},
                {"role": "user", "content": first_message},
            ],
            "sources": {},
            "computed_deadlines": [],
            "tool_calls_used": 0,
            "tokens_used": 0,
            "elapsed_ms": 0,
            "repair_used": False,
            "nudges": 0,
            "finish_errors": 0,
            "first_pass": None,
        }

    @staticmethod
    def _first_message(
        use_case: str,
        payload: dict[str, Any],
        memo: dict[str, Any] | None,
        request: str | None = None,
    ) -> str:
        if use_case == "UC-1":
            return str(payload["question"])
        if use_case == "UC-2":
            return f"وقائع النزاع كما أوردها المحامي:\n{payload['facts']}"
        section = memo["sections"][memo["current"]]["title"] if memo else ""
        brief = json.dumps(payload.get("brief", {}), ensure_ascii=False)
        return (
            f"APPROVED BRIEF (JSON):\n{brief}\n\nLAWYER POSITION:\n{payload.get('position', '')}"
            f"\n\nSECTION_REQUEST: {request or section}"
        )

    @staticmethod
    def _tool_message(call_id: str, name: str, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "role": "tool",
            "tool_call_id": call_id,
            "name": name,
            "content": json.dumps(payload, ensure_ascii=False),
        }

    def _save(self, run: Run, state: dict[str, Any], status: str | None = None) -> None:
        run.state = dict(state)
        if status is not None:
            run.status = status
        self.session.commit()

    # ---- the loop -------------------------------------------------------------------
    def _advance(self, run: Run) -> Run:
        state = dict(run.state)
        messages: list[dict[str, Any]] = list(state["messages"])
        state["messages"] = messages
        started = time.monotonic()
        base_elapsed = int(state.get("elapsed_ms", 0))

        def tick() -> None:
            state["elapsed_ms"] = base_elapsed + int((time.monotonic() - started) * 1000)
            run.latency_ms = state["elapsed_ms"]

        while True:
            tick()
            reason = self.budget.exhausted(state)
            if reason is not None:
                return self._complete(run, state, None, label="budget_exhausted", note=reason)
            forced = self.budget.tool_calls_left(state) <= 0 or self.budget.tokens_low(state)
            finish_only = forced or bool(state.get("finish_only"))
            tools = [finish_schema(run.use_case)] + ([] if finish_only else tool_schemas())
            try:
                response = complete_with_retry(self.provider, messages, tools, MAX_OUTPUT_TOKENS)
            except LLMError as error:
                state["error"] = type(error).__name__
                state["error_detail"] = str(error)[:500]
                self._save(run, state, "failed")
                self.on_event({"type": "failed", "run_id": run.id, "error": state["error"]})
                return run
            run.llm_calls += 1
            run.tokens_in += response.usage.input_tokens
            run.tokens_out += response.usage.output_tokens
            state["tokens_used"] = int(state["tokens_used"]) + response.usage.total
            messages.append(response.as_message())

            if not response.tool_calls:
                state["nudges"] = int(state["nudges"]) + 1
                if state["nudges"] > MAX_NUDGES or forced:
                    return self._complete(
                        run, state, None, label="budget_exhausted", note="no_finish"
                    )
                messages.append(
                    {
                        "role": "user",
                        "content": "Call a tool, or call finish with the structured answer.",
                    }
                )
                continue

            outcome = self._run_calls(run, state, response.tool_calls, forced, response.usage)
            tick()
            if outcome is not None:
                return outcome
            self._save(run, state)

    def _run_calls(
        self,
        run: Run,
        state: dict[str, Any],
        calls: list[ToolCallRequest],
        forced: bool,
        usage: Usage,
    ) -> Run | None:
        """Execute the tool calls of one model turn. Returns the run when it ended or paused.

        ``usage`` is the token count of that turn. It is logged on the first executed call
        and the later calls of the same turn log 0, so per-call tokens sum correctly.
        """
        messages = state["messages"]
        turn_tokens = (usage.input_tokens, usage.output_tokens)
        for index, call in enumerate(calls):
            if call.name == "finish":
                rest = [
                    self._tool_message(other.id, other.name, {"error": "ignored_after_finish"})
                    for other in calls[index + 1 :]
                ]
                done = self._finish(run, state, call, forced)
                messages.extend(rest)
                if done is not None:
                    return done
                return None
            if forced or state.get("finish_only"):
                payload = {"error": "tool_budget_exhausted", "detail": "Call finish now."}
                messages.append(self._tool_message(call.id, call.name, payload))
                continue
            result = self.call_tool(run, state, call.name, call.arguments, *turn_tokens)
            turn_tokens = (0, 0)
            if result.pause:
                state["paused_at"] = self.now().isoformat()
                state["pending"] = {
                    "id": call.id,
                    "question": result.payload["question"],
                    "options": result.payload["options"],
                }
                state["deferred"] = [
                    self._tool_message(
                        other.id, other.name, {"error": "not_executed_run_was_paused"}
                    )
                    for other in calls[index + 1 :]
                ]
                self._save(run, state, "paused")
                self.on_event({"type": "paused", "run_id": run.id, **state["pending"]})
                return run
            messages.append(self._tool_message(call.id, call.name, result.payload))
        return None

    @staticmethod
    def _remember(state: dict[str, Any], tool: str, result: ToolResult) -> None:
        """Record what this run retrieved: the only sources the gate will accept."""
        sources = dict(state["sources"])
        for source_id, ref in result.sources.items():
            sources[source_id] = ref.model_dump()
        state["sources"] = sources
        if tool == "compute_deadline" and result.error is None:
            state["computed_deadlines"] = [*state["computed_deadlines"], result.payload]

    # ---- finish and the gate --------------------------------------------------------
    def _finish(
        self, run: Run, state: dict[str, Any], call: ToolCallRequest, forced: bool
    ) -> Run | None:
        messages = state["messages"]
        try:
            answer = ANSWER_MODELS[run.use_case].model_validate(call.arguments)
        except ValidationError as error:
            state["finish_errors"] = int(state["finish_errors"]) + 1
            if state["finish_errors"] > MAX_FINISH_ERRORS or forced:
                return self._complete(run, state, None, label="invalid_final_answer")
            problems = [
                {"field": ".".join(map(str, e["loc"])), "problem": e["msg"]} for e in error.errors()
            ]
            messages.append(
                self._tool_message(
                    call.id, "finish", {"error": "invalid_arguments", "problems": problems}
                )
            )
            return None

        retrieved = {
            key: SourceRef.model_validate(value) for key, value in state["sources"].items()
        }
        gate = citation_gate.verify_claims(
            answer.claims,  # type: ignore[attr-defined]
            retrieved,
            lambda ref: fetch_source_text(self.session, ref),
            getattr(answer, "deadlines", ()),
            state["computed_deadlines"],
        )
        if state["first_pass"] is None:
            state["first_pass"] = gate.report.as_dict()
        self.on_event({"type": "gate", "run_id": run.id, "report": gate.report.as_dict()})
        if gate.failed_claims and not state["repair_used"] and not forced:
            state["repair_used"] = True
            text = citation_gate.repair_message(load_prompt("citation_repair"), gate.failed_claims)
            messages.append(
                self._tool_message(
                    call.id, "finish", {"status": "citations_failed", "message": text}
                )
            )
            return None
        messages.append(self._tool_message(call.id, "finish", {"status": "accepted"}))
        summary, questions, disclosed = self._screen_free_text(
            answer.summary_ar,  # type: ignore[attr-defined]
            answer.open_questions_ar,  # type: ignore[attr-defined]
        )
        for claim in gate.verified:
            claim.text_ar = strip_identifiers(claim.text_ar)
        if disclosed:
            gate.report.failures.append(
                {"claim": None, "text_ar": "summary", "reasons": ["prompt_disclosure"]}
            )
        all_dropped = answer.answer_type == "answer" and not gate.verified  # type: ignore[attr-defined]
        verified = VerifiedAnswer(
            answer_type="not_found" if all_dropped else answer.answer_type,  # type: ignore[attr-defined]
            label="budget_exhausted"
            if forced
            else ("all_claims_unverified" if all_dropped else None),
            summary_ar=NOT_VERIFIED_AR if all_dropped else summary,
            claims=gate.verified,
            deadlines=gate.deadlines,
            open_questions_ar=questions,
            unsupported=gate.unsupported,
        )
        return self._complete(run, state, verified, gate_report=gate.report.as_dict())

    @staticmethod
    def _screen_free_text(summary: str, questions: list[str]) -> tuple[str, list[str], bool]:
        """Screen the two free-text fields the gate does not check.

        The summary and the open questions carry no citation, so they get two fixed checks:
        direct identifiers are removed, and text that reproduces the system prompt is
        withheld. Returns the cleaned summary, the cleaned questions, and whether the
        prompt was disclosed.
        """

        def discloses(text: str) -> bool:
            return any(marker in text for marker in PROMPT_MARKERS)

        disclosed = discloses(summary) or any(discloses(question) for question in questions)
        clean_summary = WITHHELD_AR if discloses(summary) else strip_identifiers(summary)
        kept = [strip_identifiers(question) for question in questions if not discloses(question)]
        return clean_summary, kept, disclosed

    def _complete(
        self,
        run: Run,
        state: dict[str, Any],
        answer: VerifiedAnswer | None,
        *,
        label: str | None = None,
        note: str | None = None,
        gate_report: dict[str, Any] | None = None,
        summary_ar: str = BUDGET_AR,
    ) -> Run:
        """End the run. With no verified answer, the lawyer gets an explicit empty one."""
        if answer is None:
            answer = VerifiedAnswer(answer_type="not_found", label=label, summary_ar=summary_ar)
        result = answer.model_dump()
        if note:
            result["stop_reason"] = note
        run.gate_report = {"first_pass": state.get("first_pass"), "final": gate_report}
        status = "completed"
        if run.use_case == "UC-3" and run.mode == "agent":
            memo = json.loads(json.dumps(state["memo"]))
            section = memo["sections"][memo["current"]]
            section.update(status="proposed", answer=result, gate_report=run.gate_report)
            state["memo"] = memo
            result, status = {"memo": memo}, "awaiting_approval"
        run.result = result
        self._save(run, state, status)
        self.on_event({"type": status, "run_id": run.id})
        return run


__all__ = ["TOOLS", "Harness"]
