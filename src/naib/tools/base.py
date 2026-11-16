"""Shared pieces of the tool layer: the context, source references and output bounding.

Every tool is a plain function ``run(ctx, args) -> ToolResult`` with a Pydantic input model.
A ``ToolResult`` has two parts:

- ``payload``: the JSON the model sees. Retrieved text is wrapped in
  ``<source id="..."> ... </source>``, which the system prompt declares untrusted data.
- ``sources``: the source references behind that payload, keyed by source id. The harness
  keeps them for the citation gate; the model never writes them.

Source ids are short and stable inside one database: ``L<row id>`` for a law article chunk
and ``J<judgment id>:<section>`` for a judgment section.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from naib.ingest.laws import AliasTable

Embedder = Callable[[str], Sequence[float]]

SNIPPET_CHARS = 700
RESULT_CHARS = 9000


class ToolInput(BaseModel):
    """Base class of every tool input: unknown arguments are rejected."""

    model_config = ConfigDict(extra="forbid")


class SourceRef(BaseModel):
    """A citable source returned by a tool. The citation gate verifies quotes against it."""

    source_id: str
    source_type: Literal["law", "judgment"]
    law_name: str | None = None
    article_number: int | None = None
    status: str | None = None
    case_number: str | None = None
    year_ah: str | None = None
    section: str | None = None
    chunk_id: int | None = None
    court: str | None = None
    outcome: str | None = None


@dataclass
class ToolContext:
    session: Session
    aliases: AliasTable
    embedder: Embedder | None = None
    retrieval_mode: str = "hybrid"


@dataclass
class ToolResult:
    payload: dict[str, Any]
    sources: dict[str, SourceRef] = field(default_factory=dict)
    pause: bool = False

    @property
    def error(self) -> str | None:
        error = self.payload.get("error")
        return str(error) if error else None


def law_source_id(row_id: int) -> str:
    return f"L{row_id}"


def judgment_source_id(judgment_id: int, section: str) -> str:
    return f"J{judgment_id}:{section}"


def wrap_source(source_id: str, text: str) -> str:
    """Wrap retrieved text in the untrusted-data delimiter.

    A closing tag inside the text is defused so that a poisoned document cannot end its own
    wrapper early and smuggle text outside it.
    """
    safe = text.replace("</source", "< /source").replace("<source", "< source")
    return f'<source id="{source_id}">{safe}</source>'


def snippet(text: str, limit: int = SNIPPET_CHARS) -> tuple[str, bool]:
    """Return the first ``limit`` characters, cut at a word boundary, and a truncated flag."""
    if len(text) <= limit:
        return text, False
    cut = text.rfind(" ", 0, limit)
    return text[: cut if cut > limit // 2 else limit], True


def bound_results(
    items: list[dict[str, Any]], budget: int = RESULT_CHARS
) -> tuple[list[dict[str, Any]], bool]:
    """Keep leading items while their text fits ``budget`` characters."""
    kept: list[dict[str, Any]] = []
    used = 0
    for item in items:
        size = len(str(item.get("text", "")))
        if kept and used + size > budget:
            return kept, True
        kept.append(item)
        used += size
    return kept, False


def error_result(code: str, **details: Any) -> ToolResult:
    """A structured error the model can read and recover from."""
    return ToolResult({"error": code, **details})
