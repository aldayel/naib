"""Integration check: the real golden set against the real corpus and database.

Skipped unless ``NAIB_KB_PATH`` points at the knowledge-base directory, because the
repository does not vendor the law store. Needs the compose database with the pilot
judgments ingested.
"""

import os
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from naib.eval.goldenset import (
    db_judgment_lookup,
    law_files,
    load_items,
    load_law_chunks,
    validate_items,
)
from naib.settings import get_settings

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.integration
def test_real_goldenset_passes_against_the_corpus() -> None:
    kb_env = os.environ.get("NAIB_KB_PATH")
    if not kb_env:
        pytest.skip("set NAIB_KB_PATH to the knowledge-base directory")

    items = load_items(ROOT / "evals" / "goldenset" / "commercial.yaml")
    chunks = load_law_chunks(law_files(Path(kb_env)))
    engine = create_engine(get_settings().db_url)
    try:
        with Session(engine) as session:
            proofs = validate_items(items, chunks, db_judgment_lookup(session))
    finally:
        engine.dispose()

    sources = sum(len(item.expected_sources) for item in items)
    judgments = sum(len(item.expected_judgments) for item in items)
    deadlines = sum(item.expected_deadline is not None for item in items)
    assert len(items) == 44
    assert len(proofs) == sources + judgments + deadlines
