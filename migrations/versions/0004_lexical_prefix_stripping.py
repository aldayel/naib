"""Rebuild the lexical index with the Arabic article stripped from every word.

Revision ID: 0004_lexical_prefix
Revises: 0003_runs_and_texts
Create Date: 2026-11-16

The generated ``tsv`` column of both searchable tables is replaced by one computed with
``LEXICAL_TSV`` (see store/models.py). Measured effect on the golden-set law items is in
docs/ingestion-report.md.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from naib.store.models import LEXICAL_TSV

revision: str = "0004_lexical_prefix"
down_revision: str | None = "0003_runs_and_texts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLES = {"law_articles": "ix_law_articles_tsv", "judgment_sections": "ix_judgment_sections_tsv"}


def _rebuild(expression: str) -> None:
    for table, index in _TABLES.items():
        op.drop_index(index, table_name=table)
        op.drop_column(table, "tsv")
        op.add_column(
            table,
            sa.Column(
                "tsv",
                postgresql.TSVECTOR(),
                sa.Computed(expression, persisted=True),
                nullable=False,
            ),
        )
        op.create_index(index, table, ["tsv"], postgresql_using="gin")


def upgrade() -> None:
    _rebuild(LEXICAL_TSV)


def downgrade() -> None:
    _rebuild("to_tsvector('simple', text_norm)")
