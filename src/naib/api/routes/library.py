"""Read-only browsing for the web panel: past runs, corpus counts and the law library.

Nothing here calls the model or writes to the database. The library reads the same
``law_articles`` rows the tools search, so what a lawyer browses is exactly what the agent
can cite.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from naib.agent.runtime import get_engine
from naib.settings import Settings, get_settings
from naib.store.models import Judgment, LawArticle, Run, ToolCall

router = APIRouter()
SettingsDep = Annotated[Settings, Depends(get_settings)]
TITLE_CHARS = 160


def run_title(run_input: dict[str, Any]) -> str:
    """The text the user typed for a run, shortened for a list row."""
    text = run_input.get("question") or run_input.get("facts") or run_input.get("position") or ""
    text = " ".join(str(text).split())
    return text if len(text) <= TITLE_CHARS else text[:TITLE_CHARS].rstrip() + "…"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


@router.get("/runs")
def list_runs(
    settings: SettingsDep,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    use_case: Annotated[str | None, Query(pattern="^UC-[123]$")] = None,
) -> list[dict[str, Any]]:
    """The most recent runs, newest first, without their answers or traces."""
    calls = select(ToolCall.run_id, func.count().label("n")).group_by(ToolCall.run_id).subquery()
    query = (
        select(Run, func.coalesce(calls.c.n, 0))
        .outerjoin(calls, calls.c.run_id == Run.id)
        .order_by(Run.created_at.desc())
        .limit(limit)
    )
    if use_case:
        query = query.where(Run.use_case == use_case)
    with Session(get_engine(settings.db_url)) as session:
        return [
            {
                "id": run.id,
                "use_case": run.use_case,
                "mode": run.mode,
                "status": run.status,
                "title": run_title(run.input),
                "label": (run.result or {}).get("label"),
                "answer_type": (run.result or {}).get("answer_type"),
                "tool_calls": tool_calls,
                "latency_ms": run.latency_ms,
                "created_at": _iso(run.created_at),
            }
            for run, tool_calls in session.execute(query).all()
        ]


@router.get("/corpus")
def corpus_stats(settings: SettingsDep) -> dict[str, Any]:
    """How much the agent can search: laws, article chunks, judgments and their years."""
    with Session(get_engine(settings.db_url)) as session:
        laws = session.scalar(select(func.count(func.distinct(LawArticle.law_name)))) or 0
        articles = session.scalar(select(func.count()).select_from(LawArticle)) or 0
        judgments, first, last = session.execute(
            select(func.count(), func.min(Judgment.year_ah), func.max(Judgment.year_ah))
        ).one()
    return {
        "laws": laws,
        "articles": articles,
        "judgments": judgments or 0,
        "years_ah": [first, last] if first else None,
    }


@router.get("/laws")
def list_laws(settings: SettingsDep) -> list[dict[str, Any]]:
    """One row per law with its tier, status and number of article chunks."""
    query = (
        select(
            LawArticle.law_name,
            func.min(LawArticle.tier),
            func.min(LawArticle.status),
            func.count(),
            func.min(LawArticle.source_url),
        )
        .group_by(LawArticle.law_name)
        .order_by(LawArticle.law_name)
    )
    with Session(get_engine(settings.db_url)) as session:
        return [
            {"name": name, "tier": tier, "status": law_status, "articles": count, "source_url": url}
            for name, tier, law_status, count, url in session.execute(query).all()
        ]


@router.get("/laws/articles")
def law_articles(
    settings: SettingsDep, name: Annotated[str, Query(min_length=1)]
) -> dict[str, Any]:
    """The full text of one law, article by article, in article order."""
    query = (
        select(LawArticle)
        .where(LawArticle.law_name == name)
        .order_by(LawArticle.article_number.nulls_last(), LawArticle.id)
    )
    with Session(get_engine(settings.db_url)) as session:
        rows = session.scalars(query).all()
        if not rows:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "law not found")
        return {
            "name": name,
            "tier": rows[0].tier,
            "status": rows[0].status,
            "source_url": rows[0].source_url,
            "articles": [
                {
                    "chunk_id": row.chunk_id,
                    "number": row.article_number,
                    "label": row.article_label,
                    "chapter": row.chapter,
                    "text": row.text,
                }
                for row in rows
            ],
        }
