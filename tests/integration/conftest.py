"""Integration fixtures: a separate ``naib_test`` database filled with small real fixtures.

The development database is never touched. ``naib_test`` is dropped and rebuilt once per test
session, then filled with:

- the law articles in ``tests/fixtures/laws_sample.jsonl`` (real text, see SOURCE.md);
- the first 20 pilot judgment PDFs, when the knowledge base folder is present;
- the ten synthetic poisoned judgments of the injection suite.

No embeddings are computed: tools run in lexical mode, so no GPU or model download is needed.
"""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from naib.agent.runtime import ALIASES_PATH, build_harness, get_engine
from naib.api.main import app
from naib.eval.injection import insert_poisoned, load_poisoned
from naib.ingest.judgments import JudgmentIngestStats, ingest_judgments
from naib.ingest.laws import AliasTable, ingest_laws, load_alias_table
from naib.settings import Settings, get_settings
from naib.store.db import database_reachable
from naib.store.models import Base
from naib.tools.base import ToolContext

FIXTURES = Path(__file__).parents[1] / "fixtures"
LAW_NAMES = [
    "نظام المحاكم التجارية",
    "نظام الأوراق التجارية",
    "نظام الشركات",
    "نظام الشركات القديم",
]
PDF_LIMIT = 20


@pytest.fixture(scope="session")
def test_settings() -> Settings:
    base = get_settings()
    if not database_reachable(base.db_url, 3):
        pytest.skip("PostgreSQL is not reachable; start it with `docker compose up -d db`")
    url = make_url(base.db_url).set(database="naib_test")
    return base.model_copy(
        update={
            "db_url": url.render_as_string(hide_password=False),
            "llm_provider": "fake",
            "fake_llm_script": None,
            "embed_device": "none",
            "evaluation_mode": True,
            # Open mode, whatever the developer's .env says; test_auth.py sets its own codes.
            "lawyer_access_code": None,
            "student_access_code": None,
        }
    )


@pytest.fixture(scope="session")
def engine(test_settings: Settings) -> Iterator[Engine]:
    admin = create_engine(get_settings().db_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text("DROP DATABASE IF EXISTS naib_test WITH (FORCE)"))
        connection.execute(text("CREATE DATABASE naib_test"))
    admin.dispose()
    engine = get_engine(test_settings.db_url)
    with engine.begin() as connection:
        connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def aliases() -> AliasTable:
    return load_alias_table(ALIASES_PATH, LAW_NAMES)


@pytest.fixture(scope="session")
def pilot_pdfs() -> list[Path]:
    folder = get_settings().kb_path / "judgments_pilot"
    return sorted(folder.glob("*.pdf"))[:PDF_LIMIT] if folder.is_dir() else []


@pytest.fixture(scope="session")
def ingest_stats(
    engine: Engine, aliases: AliasTable, pilot_pdfs: list[Path]
) -> JudgmentIngestStats:
    """Fill the test database once; returns the stats of the judgment ingestion."""
    with Session(engine) as session:
        ingest_laws(session, [FIXTURES / "laws_sample.jsonl"], aliases)
        session.commit()
        stats = ingest_judgments(session, pilot_pdfs, aliases)
        insert_poisoned(session, load_poisoned())
    return stats


@pytest.fixture
def session(engine: Engine, ingest_stats: JudgmentIngestStats) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture
def ctx(session: Session, aliases: AliasTable) -> ToolContext:
    return ToolContext(session=session, aliases=aliases, embedder=None, retrieval_mode="lexical")


@pytest.fixture
def client(test_settings: Settings, ingest_stats: JudgmentIngestStats) -> Iterator[TestClient]:
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def harness_factory(session: Session, test_settings: Settings):  # type: ignore[no-untyped-def]
    def make(provider):  # type: ignore[no-untyped-def]
        return build_harness(session, test_settings, provider=provider)

    return make
