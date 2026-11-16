"""Load the law JSONL into PostgreSQL.

The source file is read-only. Every row is normalized with the same function used by
search and the citation gate, the article heading is parsed for its ordinal, and law names
are resolved through the curated alias table in ``data/law_aliases.yaml``.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from naib.ingest.ordinals import parse_article_number
from naib.store.models import LawArticle
from naib.text.normalize import normalize

_HEADING_RE = re.compile(r"^\s*الماد[ةه]\s+([^\n:]+)", re.MULTILINE)
_CHAPTER_RE = re.compile(r"^\s*(?:الباب|الفصل)\s+([^\n]+)", re.MULTILINE)


@dataclass(frozen=True)
class AliasTable:
    """Normalized alias -> canonical law name, plus the aliases of each canonical name."""

    canonical_by_norm: dict[str, str]
    aliases_by_canonical: dict[str, tuple[str, ...]]

    def resolve(self, name: str) -> str | None:
        return self.canonical_by_norm.get(normalize(name))

    def aliases_for(self, canonical: str) -> tuple[str, ...]:
        return self.aliases_by_canonical.get(canonical, (canonical,))


@dataclass(frozen=True)
class LawRecord:
    chunk_id: str
    law_name: str
    law_name_norm: str
    law_aliases: tuple[str, ...]
    article_number: int | None
    article_label: str | None
    chapter: str | None
    tier: str
    status: str
    source_url: str | None
    text: str
    text_norm: str
    content_sha256: str


@dataclass(frozen=True)
class IngestStats:
    seen: int
    rows_in_db: int
    empty_texts: int
    unresolved_law_names: tuple[str, ...]


def load_alias_table(
    path: Path,
    canonical_names: Iterable[str] = (),
) -> AliasTable:
    """Build the alias table from YAML and the canonical names already in the store."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    aliases: dict[str, str] = raw.get("aliases", {})

    canonical_by_norm: dict[str, str] = {}
    aliases_by_canonical: dict[str, list[str]] = {}

    for canonical in canonical_names:
        canonical_by_norm[normalize(canonical)] = canonical
        aliases_by_canonical.setdefault(canonical, [canonical])

    for alias, canonical in aliases.items():
        canonical_by_norm[normalize(alias)] = canonical
        canonical_by_norm.setdefault(normalize(canonical), canonical)
        aliases_by_canonical.setdefault(canonical, [canonical])
        if alias not in aliases_by_canonical[canonical]:
            aliases_by_canonical[canonical].append(alias)

    return AliasTable(
        canonical_by_norm=canonical_by_norm,
        aliases_by_canonical={
            canonical: tuple(forms) for canonical, forms in aliases_by_canonical.items()
        },
    )


def article_heading(text: str) -> str | None:
    """Return the raw ``المادة ...`` heading line, if the chunk starts with one."""
    match = _HEADING_RE.search(text)
    return match.group(0).strip() if match else None


def chapter_heading(text: str) -> str | None:
    match = _CHAPTER_RE.search(text)
    return match.group(0).strip() if match else None


def article_number_from_text(text: str, fallback: str | None = None) -> int | None:
    """Parse the full heading in ``text``; use ``fallback`` only when no heading exists."""
    heading = article_heading(text)
    if heading is not None:
        return parse_article_number(heading)
    return parse_article_number(fallback)


def content_sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_record(raw: dict[str, Any], aliases: AliasTable) -> LawRecord:
    """Convert one JSONL object into the row shape stored in ``law_articles``."""
    law_name = str(raw["law_name"])
    canonical = aliases.resolve(law_name) or law_name
    text = str(raw["text"])
    text_norm = normalize(text)
    source_url = raw.get("source_url")
    return LawRecord(
        chunk_id=str(raw["chunk_id"]),
        law_name=canonical,
        law_name_norm=normalize(canonical),
        law_aliases=aliases.aliases_for(canonical),
        article_number=article_number_from_text(text, raw.get("article_number")),
        article_label=article_heading(text),
        chapter=chapter_heading(text),
        tier=str(raw.get("tier", "supporting")),
        status=str(raw.get("status", "in_force")),
        source_url=str(source_url) if source_url is not None else None,
        text=text,
        text_norm=text_norm,
        content_sha256=content_sha256(text_norm),
    )


def read_jsonl(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if line:
                yield json.loads(line)


def build_records(paths: Iterable[Path], aliases: AliasTable) -> Iterator[LawRecord]:
    for path in paths:
        for raw in read_jsonl(path):
            yield build_record(raw, aliases)


def ingest_laws(
    session: Session,
    paths: Iterable[Path],
    aliases: AliasTable,
) -> IngestStats:
    """Upsert every JSONL row by ``chunk_id``; safe to run twice."""
    seen = 0
    empty_texts = 0
    unresolved: set[str] = set()

    for record in build_records(paths, aliases):
        seen += 1
        if not record.text_norm:
            empty_texts += 1
            continue
        if record.law_name_norm not in aliases.canonical_by_norm:
            unresolved.add(record.law_name)

        statement = insert(LawArticle).values(
            chunk_id=record.chunk_id,
            law_name=record.law_name,
            law_name_norm=record.law_name_norm,
            law_aliases=list(record.law_aliases),
            article_number=record.article_number,
            article_label=record.article_label,
            chapter=record.chapter,
            tier=record.tier,
            status=record.status,
            source_url=record.source_url,
            text=record.text,
            text_norm=record.text_norm,
            content_sha256=record.content_sha256,
        )
        statement = statement.on_conflict_do_update(
            index_elements=[LawArticle.chunk_id],
            set_={
                "law_name": statement.excluded.law_name,
                "law_name_norm": statement.excluded.law_name_norm,
                "law_aliases": statement.excluded.law_aliases,
                "article_number": statement.excluded.article_number,
                "article_label": statement.excluded.article_label,
                "chapter": statement.excluded.chapter,
                "tier": statement.excluded.tier,
                "status": statement.excluded.status,
                "source_url": statement.excluded.source_url,
                "text": statement.excluded.text,
                "text_norm": statement.excluded.text_norm,
                "content_sha256": statement.excluded.content_sha256,
            },
        )
        session.execute(statement)

    session.flush()
    rows_in_db = session.scalar(select(func.count()).select_from(LawArticle)) or 0
    return IngestStats(
        seen=seen,
        rows_in_db=int(rows_in_db),
        empty_texts=empty_texts,
        unresolved_law_names=tuple(sorted(unresolved)),
    )


def get_article(
    session: Session,
    law: str,
    number: int,
    aliases: AliasTable,
) -> LawArticle | None:
    """Return one article by law name (or alias) and integer article number."""
    canonical = aliases.resolve(law) or law
    statement = (
        select(LawArticle)
        .where(
            LawArticle.law_name_norm == normalize(canonical),
            LawArticle.article_number == number,
        )
        .order_by(LawArticle.chunk_id)
        .limit(1)
    )
    return session.scalars(statement).first()
