"""Per-tool-call token counts and an append-only approval history.

Revision ID: 0005_audit_history
Revises: 0004_lexical_prefix
Create Date: 2026-11-16

- ``tool_calls.tokens_in`` / ``tokens_out``: tokens of the model turn that requested the
  call (see the ``ToolCall`` docstring in store/models.py). Existing rows get 0, because the
  per-turn numbers of past runs were never stored.
- ``approvals.note``: the lawyer's note on a rejection.
- ``uq_approval_section`` is dropped: every decision is now its own row, so a section can
  have several. Existing rows are kept as they are.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005_audit_history"
down_revision: str | None = "0004_lexical_prefix"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TOKEN_COMMENT = "{kind} tokens of the model turn that requested this call (first call only)"


def upgrade() -> None:
    for column, kind in (("tokens_in", "input"), ("tokens_out", "output")):
        op.add_column(
            "tool_calls",
            sa.Column(
                column,
                sa.Integer(),
                nullable=False,
                server_default="0",
                comment=_TOKEN_COMMENT.format(kind=kind),
            ),
        )
    op.add_column("approvals", sa.Column("note", sa.Text(), nullable=True))
    op.drop_constraint("uq_approval_section", "approvals", type_="unique")


def downgrade() -> None:
    # One row per section again: keep the latest decision, delete the history.
    op.execute(
        "DELETE FROM approvals a USING approvals b "
        "WHERE a.run_id = b.run_id AND a.section_key = b.section_key AND a.id < b.id"
    )
    op.create_unique_constraint("uq_approval_section", "approvals", ["run_id", "section_key"])
    op.drop_column("approvals", "note")
    op.drop_column("tool_calls", "tokens_out")
    op.drop_column("tool_calls", "tokens_in")
