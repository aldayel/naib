"""get_judgment: one judgment with metadata, court summary and paged sections."""

from __future__ import annotations

from typing import Literal

from pydantic import Field
from sqlalchemy import select

from naib.store.models import Judgment
from naib.tools.base import (
    SourceRef,
    ToolContext,
    ToolInput,
    ToolResult,
    error_result,
    judgment_source_id,
    wrap_source,
)

SECTION_CHARS = 2500
_ORDER = ("summary", "facts", "reasons", "ruling")

DESCRIPTION = """Returns one commercial-court judgment: metadata, the court summary and its sections.
Use when: a search result looks relevant and you need its reasoning or ruling in full. Do not use when: you are still looking for relevant cases; use search_judgments.
Arguments: case_number — digits as shown in search results, e.g. "4470124771"; year — optional Hijri year when the number exists in several years; section — optional single section (summary | facts | reasons | ruling); offset — character offset for paging a long section (use next_offset from the previous call).
Returns: case_number, year_ah, court, circuit, instance, outcome, and sections[] with source_id, section, text inside <source> tags (first 2500 characters from offset) and next_offset (null when the section is complete). Party names are pseudonyms.
Errors: judgment_not_found, ambiguous_case_number (returns the years; call again with year), section_not_found (returns available sections)."""


class Input(ToolInput):
    case_number: str = Field(pattern=r"^[0-9]{1,15}$", description="Case number digits.")
    year: int | None = Field(default=None, ge=1400, le=1500, description="Hijri year.")
    section: Literal["summary", "facts", "reasons", "ruling"] | None = Field(
        default=None, description="Return only this section."
    )
    offset: int = Field(default=0, ge=0, description="Character offset inside the section.")


def run(ctx: ToolContext, args: Input) -> ToolResult:
    statement = select(Judgment).where(Judgment.case_number == args.case_number)
    if args.year is not None:
        statement = statement.where(Judgment.year_ah == str(args.year))
    judgments = ctx.session.scalars(statement.order_by(Judgment.year_ah, Judgment.id)).all()
    if not judgments:
        return error_result("judgment_not_found", case_number=args.case_number)
    if len(judgments) > 1:
        return error_result("ambiguous_case_number", years=[j.year_ah for j in judgments])
    judgment = judgments[0]
    texts = {text.section: text.text for text in judgment.texts}
    wanted = [args.section] if args.section else [key for key in _ORDER if key in texts]
    if args.section and args.section not in texts:
        return error_result("section_not_found", available=[k for k in _ORDER if k in texts])

    sections = []
    sources: dict[str, SourceRef] = {}
    for key in wanted:
        full = texts[key]
        start = args.offset if args.section else 0
        end = min(start + SECTION_CHARS, len(full))
        if end < len(full):
            cut = full.rfind(" ", start, end)
            end = cut if cut > start else end
        source_id = judgment_source_id(judgment.id, key)
        sections.append(
            {
                "source_id": source_id,
                "section": key,
                "text": wrap_source(source_id, full[start:end]),
                "next_offset": end if end < len(full) else None,
            }
        )
        sources[source_id] = SourceRef(
            source_id=source_id,
            source_type="judgment",
            case_number=judgment.case_number,
            year_ah=judgment.year_ah,
            section=key,
            court=judgment.court,
            outcome=judgment.outcome,
        )
    payload = {
        "case_number": judgment.case_number,
        "year_ah": judgment.year_ah,
        "court": judgment.court,
        "circuit": judgment.circuit,
        "instance": judgment.instance,
        "outcome": judgment.outcome,
        "sections": sections,
        "truncated": any(section["next_offset"] is not None for section in sections),
    }
    return ToolResult(payload, sources)
