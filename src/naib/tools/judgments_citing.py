"""judgments_citing: judgments that cite one article, from the citation graph."""

from __future__ import annotations

from pydantic import Field
from sqlalchemy import func, select

from naib.store.models import CitationEdge, Judgment, JudgmentText
from naib.text.normalize import normalize
from naib.tools.base import (
    SourceRef,
    ToolContext,
    ToolInput,
    ToolResult,
    error_result,
    judgment_source_id,
    wrap_source,
)
from naib.tools.get_article import close_law_names

CONTEXT_CHARS = 300

DESCRIPTION = """Lists commercial-court judgments that cite a given article of a law, newest first.
Use when: you have an article (from search_law or get_article) and want cases that applied it. Do not use when: you are searching by facts; use search_judgments.
Arguments: law — law name or alias in Arabic, e.g. "نظام المحاكم التجارية"; article — article number as an integer, e.g. 30; k — number of results (1-10).
Returns: total (number of citing judgments in the corpus) and results[] with source_id, case_number, year_ah, court, outcome, section, matched_citation, and text: the passage around the citation inside <source> tags (about 600 characters).
Errors: law_not_found (returns close law names), no_citing_judgments (the article is not cited in the corpus; this is not evidence that it is never applied)."""


class Input(ToolInput):
    law: str = Field(min_length=2, max_length=200, description="Law name or alias in Arabic.")
    article: int = Field(ge=1, le=2000, description="Article number as an integer.")
    k: int = Field(default=10, ge=1, le=10, description="Number of results.")


def run(ctx: ToolContext, args: Input) -> ToolResult:
    canonical = ctx.aliases.resolve(args.law)
    if canonical is None:
        return error_result("law_not_found", suggestions=close_law_names(ctx, args.law))
    match = (
        CitationEdge.law_name_norm == normalize(canonical),
        CitationEdge.article_number == args.article,
    )
    total = ctx.session.scalar(
        select(func.count(func.distinct(CitationEdge.judgment_id))).where(*match)
    )
    if not total:
        return error_result("no_citing_judgments", law_name=canonical, article=args.article)
    first_edge = (
        select(func.min(CitationEdge.id).label("edge_id"))
        .where(*match)
        .group_by(CitationEdge.judgment_id)
        .subquery()
    )
    rows = ctx.session.execute(
        select(CitationEdge, Judgment)
        .join(Judgment, Judgment.id == CitationEdge.judgment_id)
        .join(first_edge, first_edge.c.edge_id == CitationEdge.id)
        .order_by(Judgment.year_ah.desc(), Judgment.case_number.desc(), Judgment.id)
        .limit(args.k)
    ).all()
    items = []
    sources: dict[str, SourceRef] = {}
    for edge, judgment in rows:
        full = (
            ctx.session.scalar(
                select(JudgmentText.text).where(
                    JudgmentText.judgment_id == judgment.id, JudgmentText.section == edge.section
                )
            )
            or ""
        )
        start = max(edge.char_offset - CONTEXT_CHARS, 0)
        end = min(edge.char_offset + CONTEXT_CHARS, len(full))
        source_id = judgment_source_id(judgment.id, edge.section)
        items.append(
            {
                "source_id": source_id,
                "case_number": judgment.case_number,
                "year_ah": judgment.year_ah,
                "court": judgment.court,
                "outcome": judgment.outcome,
                "section": edge.section,
                "matched_citation": edge.matched_text,
                "text": wrap_source(source_id, full[start:end]),
            }
        )
        sources[source_id] = SourceRef(
            source_id=source_id,
            source_type="judgment",
            case_number=judgment.case_number,
            year_ah=judgment.year_ah,
            section=edge.section,
            court=judgment.court,
            outcome=judgment.outcome,
        )
    return ToolResult(
        {
            "law_name": canonical,
            "article": args.article,
            "total": int(total),
            "results": items,
            "truncated": int(total) > len(items),
        },
        sources,
    )
