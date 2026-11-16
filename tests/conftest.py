"""Shared test fixtures.

Unit tests never touch PostgreSQL. The harness only needs the three audit tables, so the
``audit_session`` fixture creates exactly those in an in-memory SQLite database. Two
PostgreSQL-only column types are mapped to their SQLite equivalents for that purpose.
"""

from collections.abc import Iterator

import pytest
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from naib.store.models import Approval, Base, Run, ToolCall


@compiles(JSONB, "sqlite")
def _jsonb_as_json(element: JSONB, compiler: object, **kwargs: object) -> str:
    return "JSON"


@compiles(BigInteger, "sqlite")
def _bigint_as_integer(element: BigInteger, compiler: object, **kwargs: object) -> str:
    return "INTEGER"  # SQLite only auto-increments an INTEGER primary key


@pytest.fixture
def audit_session() -> Iterator[Session]:
    engine = create_engine("sqlite://", poolclass=StaticPool)
    Base.metadata.create_all(engine, tables=[Run.__table__, ToolCall.__table__, Approval.__table__])  # type: ignore[list-item]
    with Session(engine) as session:
        yield session
    engine.dispose()
