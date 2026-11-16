"""Hybrid retrieval: PostgreSQL lexical rank fused with dense cosine rank.

The lexical side uses the ``simple`` text-search configuration over normalized Arabic, because
PostgreSQL has no Arabic stemmer. The dense side uses the 1024-dimensional e5 embedding.
Reciprocal rank fusion (k=60) combines the two rankings without mixing incomparable scores.

Both searches (law articles, judgment chunks) share one code path: build the same filters for
the lexical and the dense query, rank each, fuse. Every ordering has a tie-breaker on the
primary key, so the same query against the same database returns the same list.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, case, func, literal, select
from sqlalchemy.orm import Session

from naib.store.models import Judgment, JudgmentSection, LawArticle
from naib.text.normalize import normalize

Embedder = Callable[[str], Sequence[float]]
MODES = ("lexical", "dense", "hybrid")
_TERM_RE = re.compile(r"[0-9a-zء-ي]{2,}")
# Function words carry no signal and make the OR-query match almost every row.
_STOPWORDS = frozenset(
    normalize(word)
    for word in [
        "من",
        "في",
        "على",
        "إلى",
        "عن",
        "ما",
        "هل",
        "هو",
        "هي",
        "أن",
        "إن",
        "أو",
        "و",
        "ثم",
        "لا",
        "لم",
        "لن",
        "قد",
        "كان",
        "كانت",
        "هذا",
        "هذه",
        "ذلك",
        "التي",
        "الذي",
        "كل",
        "بعد",
        "قبل",
        "عند",
        "مع",
        "بين",
        "حتى",
        "إذا",
        "كيف",
        "متى",
        "ماذا",
        "لماذا",
        "وفق",
        "وفقا",
        "يجوز",
        "يجب",
        "هناك",
        "أي",
    ]
)


@dataclass(frozen=True)
class SearchResult:
    chunk_id: str
    law_name: str
    article_number: int | None
    text: str
    score: float
    lexical_rank: int | None
    dense_rank: int | None
    row_id: int = 0
    status: str = "in_force"


@dataclass(frozen=True)
class JudgmentHit:
    chunk_id: int
    judgment_id: int
    case_number: str
    year_ah: str
    court: str | None
    outcome: str
    section: str
    text: str
    score: float


def rrf_fuse(rankings: Sequence[Sequence[Any]], k: int = 60) -> list[tuple[Any, float]]:
    """Fuse ranked id lists; higher is better, ties break on the id."""
    scores: dict[Any, float] = {}
    for ranking in rankings:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda item: (-item[1], item[0]))


ARTICLE_PREFIX_RE = re.compile(r"^(وال|بال|كال|فال|لل|ال)(?=\w{2})")


def query_terms(query: str) -> list[str]:
    """Content words of a query: normalized, article stripped, de-duplicated, in order."""
    words = _TERM_RE.findall(normalize(query).lower())
    terms = [ARTICLE_PREFIX_RE.sub("", word) for word in words if word not in _STOPWORDS]
    return list(dict.fromkeys(term for term in terms if len(term) >= 2))


def _term_query(term: str) -> Any:
    """Prefix match, so a query word also matches its suffixed forms (شيك -> شيكات)."""
    return func.to_tsquery("simple", f"{term}:*")


def _lexical_ids(
    session: Session,
    id_column: Any,
    tsv_column: Any,
    filters: Sequence[ColumnElement[bool]],
    terms: Sequence[str],
    limit: int,
    join: Any,
) -> list[Any]:
    """Rank rows by the IDF-weighted number of query words they contain.

    ``ts_rank`` has no notion of rare and common words, so a long article that repeats
    "النظام" outranks the one article that contains the rare word of the question. Here
    each query word counts once per row, weighted by ``ln(1 + N / df)`` where ``df`` is the
    number of rows containing it.
    """
    table = id_column.class_
    total = session.scalar(select(func.count()).select_from(table)) or 0
    weighted: list[tuple[str, float]] = []
    for term in terms:
        frequency = session.scalar(
            select(func.count()).select_from(table).where(tsv_column.op("@@")(_term_query(term)))
        )
        if frequency:
            weighted.append((term, math.log(1 + total / frequency)))
    if not weighted:
        return []
    score = sum(
        (
            case((tsv_column.op("@@")(_term_query(term)), weight), else_=0.0)
            for term, weight in weighted
        ),
        start=literal(0.0),
    )
    any_term = func.to_tsquery("simple", " | ".join(f"{term}:*" for term, _ in weighted))
    base = select(id_column) if join is None else select(id_column).join(join)
    statement = (
        base.where(tsv_column.op("@@")(any_term), *filters)
        .order_by(score.desc(), id_column)
        .limit(limit)
    )
    return list(session.scalars(statement))


def _ranked_ids(
    session: Session,
    id_column: Any,
    tsv_column: Any,
    embedding_column: Any,
    filters: Sequence[ColumnElement[bool]],
    query: str,
    embedder: Embedder | None,
    mode: str,
    candidate_limit: int,
    join: Any = None,
) -> tuple[list[Any], list[Any]]:
    """Return (lexical ids, dense ids) for one table under one set of filters."""
    if mode not in MODES:
        raise ValueError(f"unknown retrieval mode: {mode}")
    lexical: list[Any] = []
    terms = query_terms(query)
    if mode in ("lexical", "hybrid") and terms:
        lexical = _lexical_ids(
            session, id_column, tsv_column, filters, terms, candidate_limit, join
        )
    dense: list[Any] = []
    if mode in ("dense", "hybrid") and embedder is not None:
        vector = list(embedder(query))
        base = select(id_column) if join is None else select(id_column).join(join)
        statement = (
            base.where(embedding_column.is_not(None), *filters)
            .order_by(embedding_column.cosine_distance(vector), id_column)
            .limit(candidate_limit)
        )
        dense = list(session.scalars(statement))
    return lexical, dense


def search_laws(
    session: Session,
    query: str,
    *,
    embedder: Embedder | None = None,
    law_name: str | None = None,
    tier: str | None = None,
    status: str | None = None,
    limit: int = 10,
    candidate_limit: int = 50,
    mode: str = "hybrid",
) -> list[SearchResult]:
    """Search law articles with lexical, dense or hybrid retrieval."""
    filters: list[ColumnElement[bool]] = []
    if law_name is not None:
        filters.append(LawArticle.law_name_norm == normalize(law_name))
    if tier is not None:
        filters.append(LawArticle.tier == tier)
    if status is not None:
        filters.append(LawArticle.status == status)
    lexical, dense = _ranked_ids(
        session,
        LawArticle.id,
        LawArticle.tsv,
        LawArticle.embedding,
        filters,
        query,
        embedder,
        mode,
        candidate_limit,
    )
    fused = rrf_fuse([lexical, dense])[:limit]
    rows = session.scalars(
        select(LawArticle).where(LawArticle.id.in_([row_id for row_id, _ in fused]))
    ).all()
    by_id = {row.id: row for row in rows}
    lexical_rank = {row_id: rank for rank, row_id in enumerate(lexical, start=1)}
    dense_rank = {row_id: rank for rank, row_id in enumerate(dense, start=1)}
    return [
        SearchResult(
            chunk_id=by_id[row_id].chunk_id,
            law_name=by_id[row_id].law_name,
            article_number=by_id[row_id].article_number,
            text=by_id[row_id].text,
            score=score,
            lexical_rank=lexical_rank.get(row_id),
            dense_rank=dense_rank.get(row_id),
            row_id=row_id,
            status=by_id[row_id].status,
        )
        for row_id, score in fused
        if row_id in by_id
    ]


def search_judgment_chunks(
    session: Session,
    query: str,
    *,
    embedder: Embedder | None = None,
    court: str | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    section: str | None = None,
    limit: int = 8,
    candidate_limit: int = 50,
    mode: str = "hybrid",
) -> list[JudgmentHit]:
    """Search judgment chunks; at most one chunk per (judgment, section) is returned."""
    filters: list[ColumnElement[bool]] = []
    if court is not None:
        filters.append(Judgment.court.contains(court))
    if year_from is not None:
        filters.append(Judgment.year_ah >= str(year_from))
    if year_to is not None:
        filters.append(Judgment.year_ah <= str(year_to))
    if section is not None:
        filters.append(JudgmentSection.section == section)
    lexical, dense = _ranked_ids(
        session,
        JudgmentSection.id,
        JudgmentSection.tsv,
        JudgmentSection.embedding,
        filters,
        query,
        embedder,
        mode,
        candidate_limit,
        join=Judgment,
    )
    fused = rrf_fuse([lexical, dense])
    rows = session.execute(
        select(JudgmentSection, Judgment)
        .join(Judgment)
        .where(JudgmentSection.id.in_([chunk_id for chunk_id, _ in fused]))
    ).all()
    by_id = {chunk.id: (chunk, judgment) for chunk, judgment in rows}
    hits: list[JudgmentHit] = []
    seen: set[tuple[int, str]] = set()
    for chunk_id, score in fused:
        if chunk_id not in by_id:
            continue
        chunk, judgment = by_id[chunk_id]
        if (judgment.id, chunk.section) in seen:
            continue
        seen.add((judgment.id, chunk.section))
        hits.append(
            JudgmentHit(
                chunk_id=chunk.id,
                judgment_id=judgment.id,
                case_number=judgment.case_number,
                year_ah=judgment.year_ah,
                court=judgment.court,
                outcome=judgment.outcome,
                section=chunk.section,
                text=chunk.text,
                score=score,
            )
        )
        if len(hits) == limit:
            break
    return hits
