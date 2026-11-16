"""Validate judgment extraction against a manually verified truth file.

The truth file records the fields P4 owns: case number, Hijri year, court, city,
section presence, dates and citations. The non-citation fields were read from the
PDF text. Citation entries are a reviewed parser snapshot and still need a human
PDF pass.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from naib.ingest.citations import Citation
from naib.ingest.extract import ExtractedDocument, extract_document
from naib.ingest.sections import CORE_SECTIONS

SECTION_SOURCES = ("explicit", "fallback", "absent")


class ExtractionTruthError(ValueError):
    """Raised when the truth file violates the extraction contract."""


@dataclass(frozen=True)
class TruthItem:
    id: str
    sample: int
    file: str
    case_number: str
    year_ah: str
    court: str | None
    city: str | None
    sections: dict[str, str]
    dates: tuple[str, ...]
    citations: tuple[Citation, ...]


@dataclass(frozen=True)
class ItemResult:
    item: TruthItem
    mismatches: tuple[str, ...]

    @property
    def passed(self) -> bool:
        return not self.mismatches


def canonical_date(value: str) -> str:
    """Return a date as ``year/month/day`` without zero padding."""
    parts = value.split("/")
    if len(parts) != 3:
        raise ExtractionTruthError(f"date must be year/month/day: {value!r}")
    try:
        year, month, day = (int(part) for part in parts)
    except ValueError as exc:
        raise ExtractionTruthError(f"date must be numeric: {value!r}") from exc
    return f"{year}/{month}/{day}"


def _require_str(row: dict[str, Any], key: str, context: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ExtractionTruthError(f"{context}: missing or empty {key}")
    return value


def _optional_str(row: dict[str, Any], key: str, context: str) -> str | None:
    value = row.get(key)
    if value is not None and not isinstance(value, str):
        raise ExtractionTruthError(f"{context}: {key} must be a string or null")
    return value


def _sections_from_mapping(value: Any, context: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise ExtractionTruthError(f"{context}: sections must be a mapping")
    unknown = set(value) - set(CORE_SECTIONS)
    if unknown:
        raise ExtractionTruthError(f"{context}: unknown sections {sorted(unknown)}")
    sections: dict[str, str] = {}
    for key in CORE_SECTIONS:
        source = value.get(key)
        if source not in SECTION_SOURCES:
            raise ExtractionTruthError(f"{context}: section {key} must be one of {SECTION_SOURCES}")
        sections[key] = source
    return sections


def _dates_from_list(value: Any, context: str) -> tuple[str, ...]:
    if not isinstance(value, list):
        raise ExtractionTruthError(f"{context}: dates must be a list")
    dates: list[str] = []
    for raw in value:
        if not isinstance(raw, str):
            raise ExtractionTruthError(f"{context}: every date must be a string")
        date = canonical_date(raw)
        if date not in dates:
            dates.append(date)
    return tuple(dates)


def _citations_from_list(value: Any, context: str) -> tuple[Citation, ...]:
    if not isinstance(value, list):
        raise ExtractionTruthError(f"{context}: citations must be a list")
    citations: list[Citation] = []
    for raw in value:
        if not isinstance(raw, dict):
            raise ExtractionTruthError(f"{context}: every citation must be a mapping")
        citation = Citation(
            article=_require_str(raw, "article", context),
            law=_require_str(raw, "law", context),
        )
        if citation not in citations:
            citations.append(citation)
    return tuple(citations)


def _item_from_mapping(row: Any, index: int) -> TruthItem:
    context = f"item {index}"
    if not isinstance(row, dict):
        raise ExtractionTruthError(f"{context}: expected a mapping")
    item_id = _require_str(row, "id", context)
    context = f"item {item_id}"
    sample = row.get("sample")
    if not isinstance(sample, int) or sample < 1:
        raise ExtractionTruthError(f"{context}: sample must be a positive integer")
    return TruthItem(
        id=item_id,
        sample=sample,
        file=_require_str(row, "file", context),
        case_number=_require_str(row, "case_number", context),
        year_ah=_require_str(row, "year_ah", context),
        court=_optional_str(row, "court", context),
        city=_optional_str(row, "city", context),
        sections=_sections_from_mapping(row.get("sections"), context),
        dates=_dates_from_list(row.get("dates"), context),
        citations=_citations_from_list(row.get("citations"), context),
    )


def load_truth(path: Path) -> list[TruthItem]:
    """Load and shape-check the extraction truth YAML at ``path``."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ExtractionTruthError(f"cannot read {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise ExtractionTruthError("truth file must be a mapping")
    if raw.get("version") != 0:
        raise ExtractionTruthError("truth file version must be 0")
    rows = raw.get("items")
    if not isinstance(rows, list):
        raise ExtractionTruthError("truth file must contain an items list")
    items = [_item_from_mapping(row, index) for index, row in enumerate(rows, start=1)]
    seen_ids: set[str] = set()
    seen_samples: set[int] = set()
    for item in items:
        if item.id in seen_ids:
            raise ExtractionTruthError(f"duplicate item id {item.id!r}")
        if item.sample in seen_samples:
            raise ExtractionTruthError(f"duplicate sample {item.sample}")
        seen_ids.add(item.id)
        seen_samples.add(item.sample)
    return items


def validate_item(item: TruthItem, document: ExtractedDocument) -> tuple[str, ...]:
    """Compare one extracted document with its truth item."""
    mismatches: list[str] = []
    if not document.lines:
        mismatches.append("lines: expected non-empty extraction, got 0 lines")
    if document.case_number != item.case_number:
        mismatches.append(f"case_number: expected {item.case_number}, got {document.case_number}")
    if document.year_ah != item.year_ah:
        mismatches.append(f"year_ah: expected {item.year_ah}, got {document.year_ah}")
    if document.court != item.court:
        mismatches.append(f"court: expected {item.court}, got {document.court}")
    if document.city != item.city:
        mismatches.append(f"city: expected {item.city}, got {document.city}")
    for key in CORE_SECTIONS:
        expected = item.sections[key]
        actual = document.sections.source.get(key, "absent")
        if actual != expected:
            mismatches.append(f"{key} section: expected {expected}, got {actual}")
    expected_dates = tuple(sorted({canonical_date(value) for value in item.dates}))
    actual_dates = tuple(sorted({canonical_date(value) for value in document.dates}))
    if expected_dates != actual_dates:
        mismatches.append(f"dates: expected {expected_dates!r}, got {actual_dates!r}")
    if document.citations != item.citations:
        mismatches.append(f"citations: expected {item.citations!r}, got {document.citations!r}")
    return tuple(mismatches)


def validate_truth(items: list[TruthItem], judgments_dir: Path) -> list[ItemResult]:
    """Extract every truth item and return one result per item."""
    results: list[ItemResult] = []
    for item in items:
        try:
            document = extract_document(judgments_dir / item.file)
        except Exception as exc:
            results.append(ItemResult(item, (f"extract: {exc}",)))
            continue
        results.append(ItemResult(item, validate_item(item, document)))
    return results
