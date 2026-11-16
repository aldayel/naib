"""Create the judgment, section and citation-graph tables.

Revision ID: 0002_judgment_store
Revises: 0001_law_store
Create Date: 2026-11-16
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects import postgresql

revision: str = "0002_judgment_store"
down_revision: str | None = "0001_law_store"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "judgments",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("identifier", sa.Text(), nullable=True),
        sa.Column("case_number", sa.Text(), nullable=False),
        sa.Column("year_ah", sa.String(length=8), nullable=False),
        sa.Column("court", sa.Text(), nullable=True),
        sa.Column("city", sa.Text(), nullable=True),
        sa.Column("circuit", sa.Text(), nullable=True),
        sa.Column("instance", sa.String(length=16), nullable=False, server_default="unknown"),
        sa.Column("outcome", sa.String(length=32), nullable=False, server_default="unknown"),
        sa.Column("source_file", sa.Text(), nullable=False),
        sa.Column("text_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_number", "year_ah", name="uq_judgments_case_year"),
        sa.UniqueConstraint("text_sha256", name="uq_judgments_text_sha256"),
    )
    op.create_index("ix_judgments_year_outcome", "judgments", ["year_ah", "outcome"])

    op.create_table(
        "judgment_sections",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("judgment_id", sa.BigInteger(), nullable=False),
        sa.Column("section", sa.String(length=16), nullable=False),
        sa.Column("chunk_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("text_norm", sa.Text(), nullable=False),
        sa.Column("char_start", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("char_end", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "tsv",
            postgresql.TSVECTOR(),
            sa.Computed("to_tsvector('simple', text_norm)", persisted=True),
            nullable=False,
        ),
        sa.Column("embedding", Vector(1024), nullable=True),
        sa.ForeignKeyConstraint(["judgment_id"], ["judgments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("judgment_id", "section", "chunk_index", name="uq_section_chunk"),
    )
    op.create_index("ix_judgment_sections_judgment_id", "judgment_sections", ["judgment_id"])
    op.create_index(
        "ix_judgment_sections_tsv", "judgment_sections", ["tsv"], postgresql_using="gin"
    )
    op.create_index(
        "ix_judgment_sections_embedding",
        "judgment_sections",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "citations_graph",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("judgment_id", sa.BigInteger(), nullable=False),
        sa.Column("law_name", sa.Text(), nullable=False),
        sa.Column("law_name_norm", sa.Text(), nullable=False),
        sa.Column("article_number", sa.Integer(), nullable=True),
        sa.Column("matched_text", sa.Text(), nullable=False),
        sa.Column("char_offset", sa.Integer(), nullable=False),
        sa.Column("section", sa.String(length=16), nullable=False),
        sa.ForeignKeyConstraint(["judgment_id"], ["judgments.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "judgment_id",
            "law_name_norm",
            "article_number",
            "char_offset",
            name="uq_citation_edge",
        ),
    )
    op.create_index("ix_citations_graph_judgment_id", "citations_graph", ["judgment_id"])
    op.create_index(
        "ix_citations_graph_law_article",
        "citations_graph",
        ["law_name_norm", "article_number"],
    )

    op.create_table(
        "ingest_rejections",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("source_file", sa.Text(), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=False),
        sa.Column("detail", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_file"),
    )


def downgrade() -> None:
    op.drop_table("ingest_rejections")
    op.drop_table("citations_graph")
    op.drop_table("judgment_sections")
    op.drop_table("judgments")
