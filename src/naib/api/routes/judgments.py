"""Read-only judgment browser and usage statistics for the web panel.

The judgment routes read the same pseudonymized rows the tools search (``judgments``,
``judgment_sections`` and ``judgment_texts``), so a lawyer sees exactly what the agent sees.
``/stats`` summarizes the stored runs and the audit trail. Nothing here calls the model or
writes to the database.
"""

from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from naib.agent.runtime import get_engine
from naib.retrieval.hybrid import query_terms
from naib.settings import Settings, get_settings
from naib.store.models import Judgment, JudgmentSection, JudgmentText, Run, ToolCall

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_settings)]
SNIPPET_CHARS = 280
SECTION_ORDER = ("summary", "facts", "reasons", "ruling")
GATE_FIELDS: tuple[str, ...] = ("claims_checked", "claims_passed", "claims_dropped")
GATE_FIELDS += ("citations_checked", "citations_passed")


def _row(judgment: Judgment, summary: str | None) -> dict[str, Any]:
    text = " ".join((summary or "").split())
    return {
        "id": judgment.id,
        "case_number": judgment.case_number,
        "year_ah": judgment.year_ah,
        "court": judgment.court,
        "city": judgment.city,
        "circuit": judgment.circuit,
        "instance": judgment.instance,
        "outcome": judgment.outcome,
        "snippet": text if len(text) <= SNIPPET_CHARS else text[:SNIPPET_CHARS].rstrip() + "…",
    }


@router.get("/judgments")
def search_judgments(
    settings: SettingsDep,
    q: Annotated[str | None, Query(max_length=300)] = None,
    year: Annotated[str | None, Query(max_length=8)] = None,
    outcome: Annotated[str | None, Query(max_length=32)] = None,
    court: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict[str, Any]:
    """Judgments matching every word of ``q`` and the filters.

    The words go through ``query_terms``, the same normalization and article stripping the
    agent's lexical search uses, and each word also matches its longer forms (prefix match).
    """
    query = select(Judgment)
    words = query_terms(q or "")
    if words:
        terms = func.to_tsquery("simple", " & ".join(f"{word}:*" for word in words))
        hits = (
            select(
                JudgmentSection.judgment_id,
                func.max(func.ts_rank(JudgmentSection.tsv, terms)).label("rank"),
            )
            .where(JudgmentSection.tsv.op("@@")(terms))
            .group_by(JudgmentSection.judgment_id)
            .subquery()
        )
        query = query.join(hits, hits.c.judgment_id == Judgment.id).order_by(hits.c.rank.desc())
    query = query.order_by(Judgment.year_ah.desc(), Judgment.id)
    if year:
        query = query.where(Judgment.year_ah == year)
    if outcome:
        query = query.where(Judgment.outcome == outcome)
    if court:
        query = query.where(Judgment.court == court)
    with Session(get_engine(settings.db_url)) as session:
        total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
        judgments = session.scalars(query.limit(limit).offset(offset)).all()
        summaries = dict(
            session.execute(
                select(JudgmentText.judgment_id, JudgmentText.text).where(
                    JudgmentText.judgment_id.in_([j.id for j in judgments]),
                    JudgmentText.section == "summary",
                )
            ).all()
        )
        return {"total": total, "items": [_row(j, summaries.get(j.id)) for j in judgments]}


@router.get("/judgments/facets")
def judgment_facets(settings: SettingsDep) -> dict[str, Any]:
    """The values the filters offer, with how many judgments carry each."""

    def counts(column: Any, session: Session) -> list[dict[str, Any]]:
        rows = session.execute(
            select(column, func.count()).where(column.is_not(None)).group_by(column)
        ).all()
        return [{"value": value, "count": count} for value, count in rows]

    with Session(get_engine(settings.db_url)) as session:
        return {
            "years": sorted(counts(Judgment.year_ah, session), key=lambda r: r["value"]),
            "outcomes": sorted(counts(Judgment.outcome, session), key=lambda r: -r["count"]),
            "courts": sorted(counts(Judgment.court, session), key=lambda r: -r["count"]),
        }


@router.get("/judgments/{judgment_id}")
def read_judgment(judgment_id: int, settings: SettingsDep) -> dict[str, Any]:
    """One judgment with its full pseudonymized text, section by section."""
    with Session(get_engine(settings.db_url)) as session:
        judgment = session.get(Judgment, judgment_id)
        if judgment is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "judgment not found")
        texts = {text.section: text.text for text in judgment.texts}
        view = _row(judgment, texts.get("summary"))
        view["sections"] = [
            {"section": name, "text": texts[name]} for name in SECTION_ORDER if name in texts
        ]
        view["citations"] = sorted(
            {(c.law_name, c.article_number) for c in judgment.citations},
            key=lambda pair: (pair[0], pair[1] or 0),
        )
        return view


def _gate_totals(runs: list[Run]) -> dict[str, int]:
    totals = dict.fromkeys(GATE_FIELDS, 0)
    totals["first_pass_dropped"] = 0
    for run in runs:
        report = run.gate_report or {}
        final, first = report.get("final") or {}, report.get("first_pass") or {}
        for field in GATE_FIELDS:
            totals[field] += int(final.get(field) or 0)
        totals["first_pass_dropped"] += int(first.get("claims_dropped") or 0)
    return totals


@router.get("/stats")
def usage_stats(settings: SettingsDep) -> dict[str, Any]:
    """Counts over every stored run: use cases, outcomes, tools, gate, time and tokens."""
    with Session(get_engine(settings.db_url)) as session:
        runs = list(session.scalars(select(Run)).all())
        tool_rows = session.execute(
            select(
                ToolCall.tool,
                func.count(),
                func.avg(ToolCall.latency_ms),
                func.count().filter(ToolCall.error.is_not(None)),
            ).group_by(ToolCall.tool)
        ).all()
    finished = [run for run in runs if run.status == "completed" and run.latency_ms]
    latency: dict[str, dict[str, float]] = {}
    for use_case in sorted({run.use_case for run in finished}):
        values = [run.latency_ms for run in finished if run.use_case == use_case]
        latency[use_case] = {"median_ms": median(values), "runs": len(values)}
    days = Counter(run.created_at.date().isoformat() for run in runs if run.created_at)
    return {
        "runs": len(runs),
        "by_use_case": Counter(run.use_case for run in runs),
        "by_mode": Counter(run.mode for run in runs),
        "by_status": Counter(run.status for run in runs),
        "by_label": Counter(
            (run.result or {}).get("label") or (run.result or {}).get("answer_type") or "—"
            for run in runs
            if run.status == "completed" and run.use_case != "UC-3"
        ),
        "tools": [
            {"tool": tool, "calls": calls, "avg_latency_ms": float(avg or 0), "errors": errors}
            for tool, calls, avg, errors in sorted(tool_rows, key=lambda row: -row[1])
        ],
        "gate": _gate_totals(runs),
        "latency": latency,
        "tokens": {
            "in": sum(run.tokens_in for run in runs),
            "out": sum(run.tokens_out for run in runs),
            "llm_calls": sum(run.llm_calls for run in runs),
        },
        "per_day": sorted(days.items()),
    }
