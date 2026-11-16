"""search_judgments: hybrid search over sectioned, pseudonymized judgment chunks."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from naib.retrieval.hybrid import JudgmentHit, search_judgment_chunks
from naib.tools.base import (
    SourceRef,
    ToolContext,
    ToolInput,
    ToolResult,
    bound_results,
    error_result,
    judgment_source_id,
    snippet,
    wrap_source,
)

DESCRIPTION = """Searches commercial-court judgments and returns matching passages with case metadata.
Use when: you need how courts ruled on similar facts or a legal issue. Do not use when: you want judgments that cite one specific article; use judgments_citing instead.
Arguments: query — Arabic description of the facts or issue, e.g. "فسخ عقد توريد لعدم السداد"; court — optional city or court name, e.g. "الرياض"; year_from / year_to — optional Hijri years, e.g. 1443; section — optional: facts | reasons | ruling | summary; k — number of results (1-10).
Returns: results[] with source_id, case_number, year_ah, court, outcome (accepted | rejected | partial | dismissed_jurisdiction | other | unknown), section, text (a passage inside <source> tags); at most 10 items, each truncated to 700 characters. Party names are pseudonyms.
Errors: no_results (broaden the query or remove filters)."""


class Input(ToolInput):
    query: str = Field(min_length=2, max_length=500, description="Arabic facts or issue.")
    court: str | None = Field(default=None, description="City or court name filter.")
    year_from: int | None = Field(default=None, ge=1400, le=1500, description="Hijri year.")
    year_to: int | None = Field(default=None, ge=1400, le=1500, description="Hijri year.")
    section: Literal["summary", "facts", "reasons", "ruling"] | None = Field(
        default=None, description="Restrict to one judgment section."
    )
    k: int = Field(default=8, ge=1, le=10, description="Number of results.")


def hit_item(hit: JudgmentHit) -> tuple[dict[str, object], SourceRef]:
    """Build the model-facing item and the source reference of one judgment passage."""
    source_id = judgment_source_id(hit.judgment_id, hit.section)
    text, cut = snippet(hit.text)
    item: dict[str, object] = {
        "source_id": source_id,
        "case_number": hit.case_number,
        "year_ah": hit.year_ah,
        "court": hit.court,
        "outcome": hit.outcome,
        "section": hit.section,
        "text": wrap_source(source_id, text),
        "text_truncated": cut,
    }
    ref = SourceRef(
        source_id=source_id,
        source_type="judgment",
        case_number=hit.case_number,
        year_ah=hit.year_ah,
        section=hit.section,
        chunk_id=hit.chunk_id,
        court=hit.court,
        outcome=hit.outcome,
    )
    return item, ref


def run(ctx: ToolContext, args: Input) -> ToolResult:
    hits = search_judgment_chunks(
        ctx.session,
        args.query,
        embedder=ctx.embedder,
        court=args.court,
        year_from=args.year_from,
        year_to=args.year_to,
        section=args.section,
        limit=args.k,
        mode=ctx.retrieval_mode,
    )
    if not hits:
        return error_result("no_results", query=args.query)
    pairs = [hit_item(hit) for hit in hits]
    kept, truncated = bound_results([item for item, _ in pairs])
    kept_ids = {item["source_id"] for item in kept}
    return ToolResult(
        {"results": kept, "truncated": truncated},
        {ref.source_id: ref for _, ref in pairs if ref.source_id in kept_ids},
    )
