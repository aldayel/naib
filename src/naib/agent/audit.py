"""The audit trail: every tool call is written to ``tool_calls`` as it happens."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from naib.store.models import JudgmentText, LawArticle, Run, ToolCall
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
) -> ToolCall:
    """Append one row to the audit table and commit it immediately."""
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
    )
    session.add(row)
    session.commit()
    return row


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
