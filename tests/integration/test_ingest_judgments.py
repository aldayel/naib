# mypy: disable-error-code="index,union-attr,arg-type"
"""End-to-end ingestion of 20 pilot PDFs into the test database."""

from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from naib.ingest.judgments import JudgmentIngestStats, ingest_judgments
from naib.ingest.laws import AliasTable
from naib.ingest.pseudonymize import leak_scan
from naib.store.models import CitationEdge, IngestRejection, Judgment, JudgmentSection, JudgmentText

pytestmark = pytest.mark.integration
REAL = Judgment.source_file.not_like("synthetic:%")


def counts(session: Session) -> tuple[int, int, int, int]:
    return (
        session.scalar(select(func.count()).select_from(Judgment).where(REAL)) or 0,
        session.scalar(select(func.count()).select_from(JudgmentSection)) or 0,
        session.scalar(select(func.count()).select_from(CitationEdge)) or 0,
        session.scalar(select(func.count()).select_from(IngestRejection)) or 0,
    )


def test_every_file_is_kept_rejected_or_deduplicated(
    session: Session, ingest_stats: JudgmentIngestStats, pilot_pdfs: list[Path]
) -> None:
    if not pilot_pdfs:
        pytest.skip("knowledge-base/judgments_pilot is absent")
    judgments, _, _, rejections = counts(session)

    assert ingest_stats.seen == len(pilot_pdfs) == 20
    assert ingest_stats.kept + ingest_stats.rejected + ingest_stats.deduplicated == 20
    assert judgments == ingest_stats.kept and rejections == ingest_stats.rejected
    assert sum(ingest_stats.rejected_by_reason.values()) == ingest_stats.rejected
    assert ingest_stats.kept >= 15  # the pilot files are commercial-court judgments


def test_stored_judgments_have_metadata_and_sections(
    session: Session, pilot_pdfs: list[Path]
) -> None:
    if not pilot_pdfs:
        pytest.skip("knowledge-base/judgments_pilot is absent")
    for judgment in session.scalars(select(Judgment).where(REAL)).all():
        assert judgment.case_number.isdigit() and 1400 <= int(judgment.year_ah) <= 1460
        assert judgment.outcome in (
            "accepted",
            "rejected",
            "partial",
            "dismissed_jurisdiction",
            "other",
            "unknown",
        )
        assert judgment.section_source in ("explicit", "fallback")
        sections = {text.section for text in judgment.texts}
        assert sections & {"facts", "reasons", "ruling"}
        assert {chunk.section for chunk in judgment.sections} == sections


def test_no_direct_identifier_is_stored(session: Session) -> None:
    hits = [
        hit for text in session.scalars(select(JudgmentText.text)).all() for hit in leak_scan(text)
    ]

    assert hits == []


def test_running_ingestion_again_changes_nothing(
    session: Session, aliases: AliasTable, pilot_pdfs: list[Path], ingest_stats: JudgmentIngestStats
) -> None:
    if not pilot_pdfs:
        pytest.skip("knowledge-base/judgments_pilot is absent")
    before = counts(session)

    again = ingest_judgments(session, pilot_pdfs, aliases)

    assert counts(session) == before
    assert (again.seen, again.kept, again.rejected, again.deduplicated) == (
        ingest_stats.seen,
        ingest_stats.kept,
        ingest_stats.rejected,
        ingest_stats.deduplicated,
    )
