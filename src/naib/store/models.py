"""SQLAlchemy models for the law store and the judgment store.

The schema is deliberately explicit: every column that the tools, the citation gate or the
evaluation need is declared here, and Alembic owns the physical layout.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

EMBEDDING_DIM = 1024
# The lexical index strips the Arabic article and its fused forms (ال، وال، بال، لل ...)
# from the start of every word, because PostgreSQL has no Arabic stemmer and the article
# alone makes "المحكمة" and "محكمة" different tokens. retrieval/hybrid.py applies the same
# rule to query words (ARTICLE_PREFIX_RE); the two must stay identical.
LEXICAL_TSV = (
    "to_tsvector('simple', regexp_replace(text_norm, "
    "'\\m(وال|بال|كال|فال|لل|ال)(?=\\w{2})', '', 'g'))"
)


class Base(DeclarativeBase):
    """Declarative base shared by every table."""


class LawArticle(Base):
    """One article chunk of a Saudi law, regulation or ruleset."""

    __tablename__ = "law_articles"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    chunk_id: Mapped[str] = mapped_column(String(128), unique=True)
    law_name: Mapped[str] = mapped_column(Text)
    law_name_norm: Mapped[str] = mapped_column(Text)
    law_aliases: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    article_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    article_label: Mapped[str | None] = mapped_column(Text, nullable=True)
    chapter: Mapped[str | None] = mapped_column(Text, nullable=True)
    tier: Mapped[str] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(32))
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    text: Mapped[str] = mapped_column(Text)
    text_norm: Mapped[str] = mapped_column(Text)
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(LEXICAL_TSV, persisted=True),
        nullable=False,
    )
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)
    content_sha256: Mapped[str] = mapped_column(String(64))

    __table_args__ = (
        Index("ix_law_articles_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_law_articles_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index("ix_law_articles_law_article", "law_name_norm", "article_number"),
        Index("ix_law_articles_status_tier", "status", "tier"),
    )


class Judgment(Base):
    """A curated commercial-court judgment, one row per case and Hijri year."""

    __tablename__ = "judgments"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    identifier: Mapped[str | None] = mapped_column(Text, nullable=True)
    case_number: Mapped[str] = mapped_column(Text)
    year_ah: Mapped[str] = mapped_column(String(8))
    court: Mapped[str | None] = mapped_column(Text, nullable=True)
    city: Mapped[str | None] = mapped_column(Text, nullable=True)
    circuit: Mapped[str | None] = mapped_column(Text, nullable=True)
    instance: Mapped[str] = mapped_column(String(16), default="unknown")
    outcome: Mapped[str] = mapped_column(String(32), default="unknown")
    section_source: Mapped[str] = mapped_column(String(16), default="explicit")
    source_file: Mapped[str] = mapped_column(Text)
    text_sha256: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    sections: Mapped[list[JudgmentSection]] = relationship(
        back_populates="judgment", cascade="all, delete-orphan"
    )
    texts: Mapped[list[JudgmentText]] = relationship(
        back_populates="judgment", cascade="all, delete-orphan"
    )
    citations: Mapped[list[CitationEdge]] = relationship(
        back_populates="judgment", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("case_number", "year_ah", name="uq_judgments_case_year"),
        UniqueConstraint("text_sha256", name="uq_judgments_text_sha256"),
        Index("ix_judgments_year_outcome", "year_ah", "outcome"),
    )


class JudgmentText(Base):
    """The full pseudonymized text of one section of a judgment.

    Chunks in ``judgment_sections`` carry character offsets into this text, and the citation
    gate verifies quotes against it.
    """

    __tablename__ = "judgment_texts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    judgment_id: Mapped[int] = mapped_column(
        ForeignKey("judgments.id", ondelete="CASCADE"), index=True
    )
    section: Mapped[str] = mapped_column(String(16))
    text: Mapped[str] = mapped_column(Text)

    judgment: Mapped[Judgment] = relationship(back_populates="texts")

    __table_args__ = (UniqueConstraint("judgment_id", "section", name="uq_judgment_text"),)


class Run(Base):
    """One agent or baseline run: the audit record shown to the lawyer as a trace."""

    __tablename__ = "runs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    use_case: Mapped[str] = mapped_column(String(8))
    mode: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24), index=True)
    input: Mapped[dict[str, Any]] = mapped_column(JSONB)
    state: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    gate_report: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    provider: Mapped[str] = mapped_column(String(32))
    model: Mapped[str] = mapped_column(String(64))
    temperature: Mapped[float] = mapped_column(default=0.0)
    prompt_version: Mapped[str] = mapped_column(String(32))
    tokens_in: Mapped[int] = mapped_column(Integer, default=0)
    tokens_out: Mapped[int] = mapped_column(Integer, default=0)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tool_calls: Mapped[list[ToolCall]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="ToolCall.seq"
    )
    approvals: Mapped[list[Approval]] = relationship(
        back_populates="run", cascade="all, delete-orphan", order_by="Approval.id"
    )


class ToolCall(Base):
    """One executed (or rejected) tool call inside a run.

    A tool call spends no tokens itself. ``tokens_in`` and ``tokens_out`` are the tokens of
    the model turn that requested the call. When one turn requests several calls, the turn's
    tokens are on the first logged call and the others carry 0, so the sum over a run never
    counts a turn twice. Calls made by fixed code (the baseline searches) carry 0. Turns that
    log no tool call (``finish``, a plain-text turn) appear only in the run totals
    (``runs.tokens_in``, ``runs.tokens_out``).
    """

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(64))
    args: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result_sha256: Mapped[str] = mapped_column(String(64))
    result_size: Mapped[int] = mapped_column(Integer)
    result_count: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(String(64), nullable=True)
    latency_ms: Mapped[int] = mapped_column(Integer)
    tokens_in: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        comment="input tokens of the model turn that requested this call (first call only)",
    )
    tokens_out: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        comment="output tokens of the model turn that requested this call (first call only)",
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped[Run] = relationship(back_populates="tool_calls")

    __table_args__ = (UniqueConstraint("run_id", "seq", name="uq_tool_call_seq"),)


class Approval(Base):
    """One decision of the lawyer on a proposed memo section (UC-3).

    The table is append-only: every decision is its own row and no row is ever updated. The
    current decision of a section is its latest row (highest ``id``); earlier rows, with the
    note of a rejection, are the history.
    """

    __tablename__ = "approvals"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(ForeignKey("runs.id", ondelete="CASCADE"), index=True)
    section_key: Mapped[str] = mapped_column(String(32))
    decision: Mapped[str] = mapped_column(String(16))
    edited_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    run: Mapped[Run] = relationship(back_populates="approvals")


class JudgmentSection(Base):
    """A paragraph-boundary chunk of one judgment section."""

    __tablename__ = "judgment_sections"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    judgment_id: Mapped[int] = mapped_column(
        ForeignKey("judgments.id", ondelete="CASCADE"), index=True
    )
    section: Mapped[str] = mapped_column(String(16))
    chunk_index: Mapped[int] = mapped_column(Integer, default=0)
    text: Mapped[str] = mapped_column(Text)
    text_norm: Mapped[str] = mapped_column(Text)
    char_start: Mapped[int] = mapped_column(Integer, default=0)
    char_end: Mapped[int] = mapped_column(Integer, default=0)
    tsv: Mapped[Any] = mapped_column(
        TSVECTOR,
        Computed(LEXICAL_TSV, persisted=True),
        nullable=False,
    )
    embedding: Mapped[Any] = mapped_column(Vector(EMBEDDING_DIM), nullable=True)

    judgment: Mapped[Judgment] = relationship(back_populates="sections")

    __table_args__ = (
        UniqueConstraint("judgment_id", "section", "chunk_index", name="uq_section_chunk"),
        Index("ix_judgment_sections_tsv", "tsv", postgresql_using="gin"),
        Index(
            "ix_judgment_sections_embedding",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class CitationEdge(Base):
    """A resolved statutory citation found in a judgment section."""

    __tablename__ = "citations_graph"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    judgment_id: Mapped[int] = mapped_column(
        ForeignKey("judgments.id", ondelete="CASCADE"), index=True
    )
    law_name: Mapped[str] = mapped_column(Text)
    law_name_norm: Mapped[str] = mapped_column(Text)
    article_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    matched_text: Mapped[str] = mapped_column(Text)
    char_offset: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(16))

    judgment: Mapped[Judgment] = relationship(back_populates="citations")

    __table_args__ = (
        UniqueConstraint(
            "judgment_id",
            "law_name_norm",
            "article_number",
            "char_offset",
            name="uq_citation_edge",
        ),
        Index("ix_citations_graph_law_article", "law_name_norm", "article_number"),
    )


class IngestRejection(Base):
    """A document rejected by curation, with a stable reason code."""

    __tablename__ = "ingest_rejections"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    source_file: Mapped[str] = mapped_column(Text, unique=True)
    reason_code: Mapped[str] = mapped_column(String(64))
    detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
