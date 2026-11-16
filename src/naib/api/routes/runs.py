"""Run endpoints: start, read, answer a paused question, approve memo sections, export."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterator
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from naib.agent.audit import approvals_view, fetch_source_text
from naib.agent.harness import Harness
from naib.agent.runtime import build_harness, get_engine
from naib.api.auth import RoleDep, require_lawyer
from naib.api.events import bus
from naib.api.export import all_sections_approved, build_docx
from naib.baseline.workflow import run_baseline
from naib.llm.adapter import LLMProvider
from naib.settings import Settings, get_settings
from naib.store.models import Run
from naib.tools.base import SourceRef

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_settings)]
MAX_INPUT_CHARS = 20_000

# Tests replace this to inject a scripted provider; None means "build from settings".
provider_override: LLMProvider | None = None


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    use_case: Literal["UC-1", "UC-2", "UC-3"]
    input: dict[str, Any]
    mode: Literal["agent", "baseline"] = "agent"
    wait: bool = True


class AnswerRequest(BaseModel):
    answer: str = Field(min_length=1, max_length=2000)
    wait: bool = True


class ApprovalRequest(BaseModel):
    section_key: str
    decision: Literal["approved", "edited", "rejected"]
    edited_text: str | None = Field(default=None, max_length=MAX_INPUT_CHARS)
    note: str | None = Field(default=None, max_length=1000)
    wait: bool = True


def _text_field(payload: dict[str, Any], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HTTPException(422, f"input.{key} must be a non-empty string")
    if len(value) > MAX_INPUT_CHARS:
        raise HTTPException(422, f"input.{key} is longer than {MAX_INPUT_CHARS} characters")
    return value.strip()


def _brief_for_memo(session: Session, brief_run_id: str) -> dict[str, Any]:
    """A compact copy of a completed UC-2 brief: claims and where they came from."""
    brief = session.get(Run, brief_run_id)
    if brief is None or brief.use_case != "UC-2" or brief.status != "completed" or not brief.result:
        raise HTTPException(422, "brief_run_id must be a completed UC-2 run")
    claims = []
    for claim in brief.result.get("claims", []):
        refs = [
            {
                k: c["source"].get(k)
                for k in ("law_name", "article_number", "case_number", "year_ah", "section")
                if c["source"].get(k) is not None
            }
            for c in claim.get("citations", [])
        ]
        claims.append(
            {"section": claim.get("section"), "text_ar": claim["text_ar"], "sources": refs}
        )
    return {
        "summary_ar": brief.result.get("summary_ar"),
        "claims": claims,
        "deadlines": brief.result.get("deadlines", []),
    }


def clean_input(session: Session, request: RunRequest) -> dict[str, Any]:
    """Validate the per-use-case input and return exactly the fields the harness reads."""
    if request.use_case == "UC-1":
        return {"question": _text_field(request.input, "question")}
    if request.use_case == "UC-2":
        return {"facts": _text_field(request.input, "facts")}
    if request.mode != "agent":
        raise HTTPException(422, "the baseline covers UC-1 and UC-2 only")
    brief_run_id = str(request.input.get("brief_run_id", ""))
    return {
        "brief_run_id": brief_run_id,
        "brief": _brief_for_memo(session, brief_run_id),
        "position": _text_field(request.input, "position"),
    }


def run_view(run: Run) -> dict[str, Any]:
    """The JSON the UI and the evaluation read: answer plus the full trace."""
    state = run.state or {}
    return {
        "id": run.id,
        "use_case": run.use_case,
        "mode": run.mode,
        "status": run.status,
        "input": {key: value for key, value in run.input.items() if key != "brief"},
        "result": run.result,
        "gate_report": run.gate_report,
        "pending_question": state.get("pending"),
        "error": state.get("error"),
        "trace": [
            {
                "seq": call.seq,
                "tool": call.tool,
                "args": call.args,
                "result": call.result,
                "result_count": call.result_count,
                "result_sha256": call.result_sha256,
                "result_size": call.result_size,
                "error": call.error,
                "latency_ms": call.latency_ms,
                # Tokens of the model turn that requested the call (see store.models.ToolCall).
                "tokens_in": call.tokens_in,
                "tokens_out": call.tokens_out,
            }
            for call in run.tool_calls
        ],
        "approvals": approvals_view(run.approvals),
        "meta": {
            "provider": run.provider,
            "model": run.model,
            "temperature": run.temperature,
            "prompt_version": run.prompt_version,
            "llm_calls": run.llm_calls,
            "tokens_in": run.tokens_in,
            "tokens_out": run.tokens_out,
            "tool_calls": len(run.tool_calls),
            "latency_ms": run.latency_ms,
        },
    }


def _execute(
    settings: Settings, work: Callable[[Harness, Session], Run], announce: Callable[[str], None]
) -> dict[str, Any]:
    """Run ``work`` in a fresh session, publishing events once the run id is known."""
    with Session(get_engine(settings.db_url)) as session:
        seen: dict[str, str] = {}

        def on_event(event: dict[str, Any]) -> None:
            if "run_id" in event and "id" not in seen:
                seen["id"] = event["run_id"]
                announce(event["run_id"])
            bus.publish(event["run_id"], event)

        harness = build_harness(session, settings, provider=provider_override, on_event=on_event)
        return run_view(work(harness, session))


def _dispatch(
    settings: Settings, work: Callable[[Harness, Session], Run], wait: bool, response: Response
) -> dict[str, Any]:
    """Run synchronously (``wait``) or in a thread, returning as soon as the id exists."""
    if wait:
        view = _execute(settings, work, lambda run_id: None)
        if view["status"] in ("paused", "awaiting_approval"):
            response.status_code = status.HTTP_202_ACCEPTED
        return view
    ready = threading.Event()
    box: dict[str, Any] = {}

    def announce(run_id: str) -> None:
        box["id"] = run_id
        ready.set()

    def target() -> None:
        try:
            _execute(settings, work, announce)
        except Exception as error:
            box["error"] = type(error).__name__
        finally:
            ready.set()

    threading.Thread(target=target, daemon=True).start()
    ready.wait(timeout=60)
    if "id" not in box:
        raise HTTPException(
            status.HTTP_500_INTERNAL_SERVER_ERROR, box.get("error", "run did not start")
        )
    response.status_code = status.HTTP_202_ACCEPTED
    return {"id": box["id"], "status": "running"}


def _load(session: Session, run_id: str) -> Run:
    run = session.get(Run, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return run


@router.post("/runs")
def create_run(
    request: RunRequest, response: Response, settings: SettingsDep, role: RoleDep
) -> dict[str, Any]:
    if request.use_case == "UC-3":
        require_lawyer(role)  # a student may research (UC-1, UC-2) but not draft a memo
    with Session(get_engine(settings.db_url)) as session:
        payload = clean_input(session, request)

    def work(harness: Harness, _session: Session) -> Run:
        if request.mode == "baseline":
            return run_baseline(harness, request.use_case, payload)
        return harness.start(request.use_case, payload)

    return _dispatch(settings, work, request.wait, response)


@router.get("/runs/{run_id}")
def read_run(run_id: str, settings: SettingsDep) -> dict[str, Any]:
    with Session(get_engine(settings.db_url)) as session:
        return run_view(_load(session, run_id))


@router.post("/runs/{run_id}/answer")
def answer_run(
    run_id: str, request: AnswerRequest, response: Response, settings: SettingsDep
) -> dict[str, Any]:
    with Session(get_engine(settings.db_url)) as session:
        if _load(session, run_id).status != "paused":
            raise HTTPException(status.HTTP_409_CONFLICT, "run is not waiting for an answer")
    bus.reopen(run_id)

    def work(harness: Harness, session: Session) -> Run:
        harness.on_event({"type": "resumed", "run_id": run_id})
        return harness.resume(_load(session, run_id), request.answer)

    return _dispatch(settings, work, request.wait, response)


@router.post("/runs/{run_id}/approval", dependencies=[Depends(require_lawyer)])
def approve_section(
    run_id: str, request: ApprovalRequest, response: Response, settings: SettingsDep
) -> dict[str, Any]:
    with Session(get_engine(settings.db_url)) as session:
        if _load(session, run_id).status != "awaiting_approval":
            raise HTTPException(status.HTTP_409_CONFLICT, "no section is waiting for a decision")
    bus.reopen(run_id)

    def work(harness: Harness, session: Session) -> Run:
        harness.on_event({"type": "resumed", "run_id": run_id})
        try:
            return harness.decide(
                _load(session, run_id),
                request.section_key,
                request.decision,
                request.edited_text,
                request.note,
            )
        except ValueError as error:
            raise HTTPException(status.HTTP_409_CONFLICT, str(error)) from error

    return _dispatch(settings, work, request.wait, response)


@router.get("/runs/{run_id}/events")
def run_events(run_id: str) -> StreamingResponse:
    def stream() -> Iterator[str]:
        for event in bus.stream(run_id):
            yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

    return StreamingResponse(
        stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"}
    )


@router.get("/runs/{run_id}/export", dependencies=[Depends(require_lawyer)])
def export_memo(run_id: str, settings: SettingsDep) -> Response:
    with Session(get_engine(settings.db_url)) as session:
        run = _load(session, run_id)
        memo = (run.result or {}).get("memo") if run.use_case == "UC-3" else None
        if memo is None or not all_sections_approved(memo):
            raise HTTPException(
                status.HTTP_409_CONFLICT, "export is blocked until every section is approved"
            )
        return Response(
            build_docx(memo),
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": f'attachment; filename="naib-memo-{run_id[:8]}.docx"'},
        )


@router.get("/runs/{run_id}/sources/{source_id}")
def read_source(run_id: str, source_id: str, settings: SettingsDep) -> dict[str, Any]:
    """Full text of a source, but only one that this run actually retrieved."""
    with Session(get_engine(settings.db_url)) as session:
        run = _load(session, run_id)
        raw = (run.state or {}).get("sources", {}).get(source_id)
        if raw is None:
            for call in run.tool_calls:  # sources of earlier memo sections live in the trace
                if f'<source id=\\"{source_id}\\">' in json.dumps(call.result):
                    raw = {
                        "source_id": source_id,
                        "source_type": "law" if source_id.startswith("L") else "judgment",
                    }
                    break
        if raw is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "source was not retrieved in this run")
        ref = SourceRef.model_validate(raw)
        return {"source": ref.model_dump(), "text": fetch_source_text(session, ref) or ""}
