"""The audit trail: every tool call is written to ``tool_calls`` as it happens."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from naib.store.models import Approval, JudgmentText, LawArticle, Run, ToolCall
from naib.tools.base import SourceRef, ToolResult


def canonical_json(value: Any) -> str:
    """Stable JSON text: the same value always hashes the same."""
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def result_count(payload: dict[str, Any]) -> int:
    for key in ("results", "sections"):
        if isinstance(payload.get(key), list):
            return len(payload[key])
    return 0


def log_tool_call(
    session: Session,
    run: Run,
    tool: str,
    arguments: dict[str, Any],
    result: ToolResult,
    latency_ms: int,
    tokens_in: int = 0,
    tokens_out: int = 0,
) -> ToolCall:
    """Append one row to the audit table and commit it immediately.

    ``tokens_in`` and ``tokens_out`` are those of the model turn that requested the call;
    the caller passes them for the first call of a turn only (see ``ToolCall``).
    """
    text = canonical_json(result.payload)
    seq = session.scalar(
        select(func.count()).select_from(ToolCall).where(ToolCall.run_id == run.id)
    )
    row = ToolCall(
        run_id=run.id,
        seq=int(seq or 0) + 1,
        tool=tool[:64],
        args=arguments,
        result=result.payload,
        result_sha256=hashlib.sha256(text.encode("utf-8")).hexdigest(),
        result_size=len(text),
        result_count=result_count(result.payload),
        error=result.error,
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
    )
    session.add(row)
    session.commit()
    return row


def approvals_view(approvals: Sequence[Approval]) -> list[dict[str, Any]]:
    """One entry per memo section, in the order the sections were first decided.

    The entry shows the current (latest) decision of the section and, under ``history``,
    every decision ever recorded for it, oldest first. ``approvals`` must be ordered by id.
    """
    by_section: dict[str, list[Approval]] = {}
    for approval in approvals:
        by_section.setdefault(approval.section_key, []).append(approval)
    return [
        {
            "section_key": section_key,
            "decision": rows[-1].decision,
            "edited_text": rows[-1].edited_text,
            "history": [
                {
                    "decision": row.decision,
                    "edited_text": row.edited_text,
                    "note": row.note,
                    "decided_at": row.created_at.isoformat() if row.created_at else None,
                }
                for row in rows
            ],
        }
        for section_key, rows in by_section.items()
    ]


def fetch_source_text(session: Session, ref: SourceRef) -> str | None:
    """Read the FULL text of a source from the database for the citation gate."""
    source_id = ref.source_id
    try:
        if source_id.startswith("L"):
            return session.scalar(
                select(LawArticle.text).where(LawArticle.id == int(source_id[1:]))
            )
        if source_id.startswith("J"):
            judgment_id, section = source_id[1:].split(":", 1)
            return session.scalar(
                select(JudgmentText.text).where(
                    JudgmentText.judgment_id == int(judgment_id), JudgmentText.section == section
                )
            )
    except ValueError:
        return None
    return None
