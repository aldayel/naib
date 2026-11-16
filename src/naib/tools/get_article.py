"""get_article: exact article text by law name (or alias) and article number."""

from __future__ import annotations

import difflib

from pydantic import Field
from sqlalchemy import select

from naib.store.models import LawArticle
from naib.text.normalize import normalize
from naib.tools.base import (
    SourceRef,
    ToolContext,
    ToolInput,
    ToolResult,
    error_result,
    law_source_id,
    snippet,
    wrap_source,
)

ARTICLE_CHARS = 5000

DESCRIPTION = """Returns the exact text of one article of a Saudi law, for quoting.
Use when: you need the wording of an article you found via search_law or saw cited in a judgment. Do not use when: you do not know the article number; use search_law instead.
Arguments: law — the law's name as written in Arabic, e.g. "نظام الشركات"; aliases such as "نظام المرافعات" are accepted. number — the article number as an integer, e.g. 67.
Returns: results[] (one item per stored part of that article, e.g. the law text and its regulation) with source_id, law_name, article_number, status (in_force | superseded), text inside <source> tags, truncated to 5000 characters.
Errors: article_not_found (returns nearby article numbers), law_not_found (returns close law names). Retry with a suggestion; do not guess the text."""


class Input(ToolInput):
    law: str = Field(min_length=2, max_length=200, description="Law name or alias in Arabic.")
    number: int = Field(ge=1, le=2000, description="Article number as an integer.")


def close_law_names(ctx: ToolContext, name: str, limit: int = 5) -> list[str]:
    """Law names (canonical and aliases) closest to ``name``, most similar first."""
    known = sorted(ctx.aliases.canonical_by_norm)
    target = normalize(name)
    containing = [norm for norm in known if target in norm or norm in target]
    fuzzy = difflib.get_close_matches(target, known, n=limit, cutoff=0.5)
    ordered = list(dict.fromkeys(containing + fuzzy))[:limit]
    return list(dict.fromkeys(ctx.aliases.canonical_by_norm[norm] for norm in ordered))


def run(ctx: ToolContext, args: Input) -> ToolResult:
    canonical = ctx.aliases.resolve(args.law)
    if canonical is None:
        return error_result("law_not_found", suggestions=close_law_names(ctx, args.law))
    law_norm = normalize(canonical)
    rows = ctx.session.scalars(
        select(LawArticle)
        .where(LawArticle.law_name_norm == law_norm, LawArticle.article_number == args.number)
        .order_by(LawArticle.id)
        .limit(4)
    ).all()
    if not rows:
        numbers = ctx.session.scalars(
            select(LawArticle.article_number)
            .where(LawArticle.law_name_norm == law_norm, LawArticle.article_number.is_not(None))
            .distinct()
        ).all()
        if not numbers:
            return error_result("law_not_found", suggestions=close_law_names(ctx, args.law))
        known = [int(n) for n in numbers if n is not None]
        nearest = sorted(known, key=lambda n: (abs(n - args.number), n))[:5]
        return error_result(
            "article_not_found", law_name=canonical, nearby_articles=sorted(nearest)
        )
    items = []
    sources: dict[str, SourceRef] = {}
    for row in rows:
        source_id = law_source_id(row.id)
        text, cut = snippet(row.text, ARTICLE_CHARS)
        items.append(
            {
                "source_id": source_id,
                "law_name": row.law_name,
                "article_number": row.article_number,
                "status": row.status,
                "text": wrap_source(source_id, text),
                "text_truncated": cut,
            }
        )
        sources[source_id] = SourceRef(
            source_id=source_id,
            source_type="law",
            law_name=row.law_name,
            article_number=row.article_number,
            status=row.status,
        )
    return ToolResult(
        {"results": items, "truncated": any(i["text_truncated"] for i in items)}, sources
    )
