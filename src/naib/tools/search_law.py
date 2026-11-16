"""search_law: hybrid search over law article chunks."""

from __future__ import annotations

from pydantic import Field

from naib.retrieval.hybrid import search_laws
from naib.tools.base import (
    SourceRef,
    ToolContext,
    ToolInput,
    ToolResult,
    bound_results,
    error_result,
    law_source_id,
    snippet,
    wrap_source,
)

DESCRIPTION = """Searches Saudi commercial-law articles and returns the best matching article snippets.
Use when: you need to find which law and article govern a question. Do not use when: you already know the law and article number; use get_article instead.
Arguments: query — Arabic search words, e.g. "مدة تقادم دعوى الشيك"; law — optional law name to search inside, e.g. "نظام الأوراق التجارية" (aliases accepted); include_superseded — set true only when the facts predate the current law; k — number of results (1-10).
Returns: results[] with source_id, law_name, article_number, status (in_force | superseded), text (a snippet inside <source> tags); at most 10 items, each snippet truncated to 700 characters.
Errors: law_not_found (returns close law names; retry with one of them), no_results (rephrase the query with the legal term)."""


class Input(ToolInput):
    query: str = Field(min_length=2, max_length=500, description="Arabic search words.")
    law: str | None = Field(default=None, description="Optional law name or alias.")
    include_superseded: bool = Field(default=False, description="Also search repealed laws.")
    k: int = Field(default=8, ge=1, le=10, description="Number of results.")


def run(ctx: ToolContext, args: Input) -> ToolResult:
    law_name: str | None = None
    if args.law is not None:
        law_name = ctx.aliases.resolve(args.law)
        if law_name is None:
            from naib.tools.get_article import close_law_names

            return error_result("law_not_found", suggestions=close_law_names(ctx, args.law))
    hits = search_laws(
        ctx.session,
        args.query,
        embedder=ctx.embedder,
        law_name=law_name,
        status=None if args.include_superseded else "in_force",
        limit=args.k,
        mode=ctx.retrieval_mode,
    )
    if not hits:
        return error_result("no_results", query=args.query)
    items = []
    sources: dict[str, SourceRef] = {}
    for hit in hits:
        source_id = law_source_id(hit.row_id)
        text, cut = snippet(hit.text)
        items.append(
            {
                "source_id": source_id,
                "law_name": hit.law_name,
                "article_number": hit.article_number,
                "status": hit.status,
                "text": wrap_source(source_id, text),
                "text_truncated": cut,
            }
        )
        sources[source_id] = SourceRef(
            source_id=source_id,
            source_type="law",
            law_name=hit.law_name,
            article_number=hit.article_number,
            status=hit.status,
        )
    kept, truncated = bound_results(items)
    return ToolResult(
        {"results": kept, "truncated": truncated},
        {item["source_id"]: sources[item["source_id"]] for item in kept},
    )
