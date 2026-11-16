"""Deterministic, resumable e5 embeddings for law articles and judgment chunks.

``sentence-transformers`` is imported lazily so unit tests and the API do not need torch.
Every document gets the ``passage: `` prefix and every query the ``query: `` prefix; this is
part of the e5 contract, not a stylistic choice.

Resumability: rows are embedded in id order and committed every batch, so an interrupted run
continues where it stopped. Rows that already have a vector are never touched.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from naib.store.models import EMBEDDING_DIM, JudgmentSection, LawArticle

PASSAGE_PREFIX = "passage: "
QUERY_PREFIX = "query: "


class DocumentEmbedder(Protocol):
    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...


class SentenceTransformerEmbedder:
    """Thin wrapper around a sentence-transformers model with e5 prefixes."""

    def __init__(
        self,
        model_name: str = "intfloat/multilingual-e5-large",
        device: str = "cuda",
        batch_size: int = 32,
    ) -> None:
        from sentence_transformers import SentenceTransformer

        self.batch_size = batch_size
        self._model: Any = SentenceTransformer(model_name, device=device)
        self._model.max_seq_length = 512
        self._model.eval()

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        vectors = self._model.encode(
            [PASSAGE_PREFIX + text for text in texts],
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [vector.tolist() for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        vector = self._model.encode(
            QUERY_PREFIX + text,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [float(value) for value in vector.tolist()]


def _check_dimension(vector: Sequence[float]) -> None:
    if len(vector) != EMBEDDING_DIM:
        raise ValueError(f"expected {EMBEDDING_DIM} dimensions, got {len(vector)}")


def _embed_pending(
    session: Session,
    model: type[LawArticle] | type[JudgmentSection],
    embedder: DocumentEmbedder,
    batch_size: int,
    limit: int | None,
    progress: Callable[[int], None] | None,
) -> int:
    """Embed rows of ``model`` whose vector is NULL, in id order, committing per batch."""
    embedded = 0
    last_id = 0
    while limit is None or embedded < limit:
        size = batch_size if limit is None else min(batch_size, limit - embedded)
        rows = session.execute(
            select(model.id, model.text)
            .where(model.embedding.is_(None), model.id > last_id)
            .order_by(model.id)
            .limit(size)
        ).all()
        if not rows:
            break
        vectors = embedder.embed_documents([row.text for row in rows])
        for row, vector in zip(rows, vectors, strict=True):
            _check_dimension(vector)
            session.execute(
                model.__table__.update()  # type: ignore[attr-defined]
                .where(model.id == row.id)
                .values(embedding=list(vector))
            )
        session.commit()
        embedded += len(rows)
        last_id = rows[-1].id
        if progress is not None:
            progress(embedded)
    return embedded


def embed_law_articles(
    session: Session,
    embedder: DocumentEmbedder,
    *,
    batch_size: int = 32,
    limit: int | None = None,
    progress: Callable[[int], None] | None = None,
) -> int:
    """Embed law articles that have no vector yet."""
    return _embed_pending(session, LawArticle, embedder, batch_size, limit, progress)


def embed_judgment_sections(
    session: Session,
    embedder: DocumentEmbedder,
    *,
    batch_size: int = 32,
    limit: int | None = None,
    progress: Callable[[int], None] | None = None,
) -> int:
    """Embed judgment chunks that have no vector yet."""
    return _embed_pending(session, JudgmentSection, embedder, batch_size, limit, progress)
