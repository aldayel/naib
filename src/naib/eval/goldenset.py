"""Evaluation helpers: load the golden set and verify every cited source.

The golden set is the ground truth for retrieval and citation evaluation. An
answerable item names a law article or a judgment and a distinctive phrase that
must occur in that source after Arabic normalization. This module checks the
structure of the set and the phrases; it never calls a model and never treats a
chunk id as ground truth.

Law phrases are checked against the law JSONL files. Judgment phrases and
``expected_judgments`` are checked against the pseudonymized text in the database,
because that is the text the agent's tools return. ``expected_deadline`` is
recomputed with the same function the compute_deadline tool uses.
"""

import json
import re
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from naib.store.models import Judgment, JudgmentText
from naib.text.normalize import normalize
from naib.tools.compute_deadline import Input as DeadlineInput
from naib.tools.compute_deadline import compute, load_holidays

USE_CASES = ("UC-1", "UC-2")
DIFFICULTIES = ("easy", "contested", "paraphrase", "not_in_corpus")
CONFIDENCES = ("high", "medium")
SOURCE_TYPES = ("law", "judgment")

VERSION = 1
MIN_ITEMS = 40
MIN_CONTESTED = 8
MIN_PARAPHRASE = 8
MIN_NOT_IN_CORPUS = 6

_CASE_NUMBER = re.compile(r"[0-9]+/[0-9]{4}")

# Full text of a judgment by "<number>/<year_ah>", or None when it is not in the store.
JudgmentLookup = Callable[[str], str | None]


class GoldensetError(ValueError):
    """Raised when the golden set or one of its sources violates the contract."""


@dataclass(frozen=True)
class ExpectedSource:
    type: str
    distinctive_phrase: str
    law_name: str | None = None
    article_number: str | None = None
    case_number: str | None = None


@dataclass(frozen=True)
class ExpectedDeadline:
    """Arguments of compute_deadline and the two due dates it must return."""

    event_date: str
    period: int
    unit: str
    calendar: str
    due_date_hijri: str
    due_date_gregorian: str
    business_days: bool = False


@dataclass(frozen=True)
class GoldensetItem:
    id: str
    use_case: str
    question_ar: str
    expected_sources: tuple[ExpectedSource, ...]
    answerable: bool
    difficulty: str
    confidence: str
    author: str
    notes: str = ""
    expected_judgments: tuple[str, ...] = ()
    expected_deadline: ExpectedDeadline | None = None


@dataclass(frozen=True)
class LawChunk:
    law_name: str
    article_number: str | None
    text: str


def law_files(kb: Path) -> list[Path]:
    """The law JSONL files of the knowledge base: the first crawl and the later additions."""
    return [
        kb / "laws" / "commercial_laws.jsonl",
        kb / "laws" / "commercial_laws_additions.jsonl",
    ]


def load_law_chunks(paths: Iterable[Path]) -> list[LawChunk]:
    """Load the law files as the minimal chunk view the validator needs."""
    chunks: list[LawChunk] = []
    for path in paths:
        try:
            with path.open(encoding="utf-8") as handle:
                for line in handle:
                    row = json.loads(line)
                    chunks.append(
                        LawChunk(
                            law_name=row["law_name"],
                            article_number=row.get("article_number"),
                            text=row["text"],
                        )
                    )
        except OSError as exc:
            raise GoldensetError(f"cannot read {path}: {exc}") from exc
    return chunks


def db_judgment_lookup(session: Session) -> JudgmentLookup:
    """Return a lookup that reads the stored text of one judgment from the database."""

    def lookup(case_number: str) -> str | None:
        number, _, year = case_number.partition("/")
        ids = session.scalars(
            select(Judgment.id).where(Judgment.case_number == number, Judgment.year_ah == year)
        ).all()
        if not ids:
            return None
        if len(ids) > 1:
            raise GoldensetError(f"case {case_number} is stored {len(ids)} times")
        texts = session.scalars(
            select(JudgmentText.text)
            .where(JudgmentText.judgment_id == ids[0])
            .order_by(JudgmentText.section)
        ).all()
        return "\n".join(texts)

    return lookup


def _require_str(row: dict[str, Any], key: str, context: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise GoldensetError(f"{context}: missing or empty {key}")
    return value


def _source_from_mapping(row: Any, context: str) -> ExpectedSource:
    if not isinstance(row, dict):
        raise GoldensetError(f"{context}: expected a mapping")
    source_type = _require_str(row, "type", context)
    if source_type not in SOURCE_TYPES:
        raise GoldensetError(f"{context}: unknown source type {source_type!r}")
    phrase = _require_str(row, "distinctive_phrase", context)
    law_name = row.get("law_name")
    article_number = row.get("article_number")
    case_number = row.get("case_number")
    for name, value in (
        ("law_name", law_name),
        ("article_number", article_number),
        ("case_number", case_number),
    ):
        if value is not None and not isinstance(value, str):
            raise GoldensetError(f"{context}: {name} must be a string")
    if source_type == "law":
        if not law_name or not article_number:
            raise GoldensetError(f"{context}: law source needs law_name and article_number")
        if case_number:
            raise GoldensetError(f"{context}: law source must not have case_number")
    if source_type == "judgment":
        if not case_number:
            raise GoldensetError(f"{context}: judgment source needs case_number")
        if law_name or article_number:
            raise GoldensetError(f"{context}: judgment source must not have law fields")
    return ExpectedSource(
        type=source_type,
        distinctive_phrase=phrase,
        law_name=law_name,
        article_number=article_number,
        case_number=case_number,
    )


def _judgments_from(row: dict[str, Any], context: str) -> tuple[str, ...]:
    raw = row.get("expected_judgments", [])
    if not isinstance(raw, list) or not all(isinstance(entry, str) for entry in raw):
        raise GoldensetError(f"{context}: expected_judgments must be a list of strings")
    return tuple(raw)


def _deadline_from(row: dict[str, Any], context: str) -> ExpectedDeadline | None:
    raw = row.get("expected_deadline")
    if raw is None:
        return None
    context = f"{context} expected_deadline"
    if not isinstance(raw, dict):
        raise GoldensetError(f"{context}: expected a mapping")
    period = raw.get("period")
    business_days = raw.get("business_days", False)
    if not isinstance(period, int) or isinstance(period, bool):
        raise GoldensetError(f"{context}: period must be an integer")
    if not isinstance(business_days, bool):
        raise GoldensetError(f"{context}: business_days must be a boolean")
    return ExpectedDeadline(
        event_date=_require_str(raw, "event_date", context),
        period=period,
        unit=_require_str(raw, "unit", context),
        calendar=_require_str(raw, "calendar", context),
        due_date_hijri=_require_str(raw, "due_date_hijri", context),
        due_date_gregorian=_require_str(raw, "due_date_gregorian", context),
        business_days=business_days,
    )


def _item_from_mapping(row: Any, index: int) -> GoldensetItem:
    context = f"item {index}"
    if not isinstance(row, dict):
        raise GoldensetError(f"{context}: expected a mapping")
    item_id = _require_str(row, "id", context)
    context = f"item {item_id}"
    use_case = _require_str(row, "use_case", context)
    question = _require_str(row, "question_ar", context)
    difficulty = _require_str(row, "difficulty", context)
    confidence = _require_str(row, "confidence", context)
    author = _require_str(row, "author", context)
    answerable = row.get("answerable")
    if not isinstance(answerable, bool):
        raise GoldensetError(f"{context}: answerable must be a boolean")
    notes = row.get("notes", "")
    if not isinstance(notes, str):
        raise GoldensetError(f"{context}: notes must be a string")
    raw_sources = row.get("expected_sources")
    if not isinstance(raw_sources, list):
        raise GoldensetError(f"{context}: expected_sources must be a list")
    sources = tuple(
        _source_from_mapping(source, f"{context} source {number}")
        for number, source in enumerate(raw_sources, start=1)
    )
    return GoldensetItem(
        id=item_id,
        use_case=use_case,
        question_ar=question,
        expected_sources=sources,
        answerable=answerable,
        difficulty=difficulty,
        confidence=confidence,
        author=author,
        notes=notes,
        expected_judgments=_judgments_from(row, context),
        expected_deadline=_deadline_from(row, context),
    )


def load_items(path: Path) -> list[GoldensetItem]:
    """Load and shape-check the YAML golden set at ``path``."""
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise GoldensetError(f"cannot read {path}: {exc}") from exc
    if not isinstance(raw, dict):
        raise GoldensetError("golden set must be a mapping")
    if raw.get("version") != VERSION:
        raise GoldensetError(f"golden set version must be {VERSION}")
    rows = raw.get("items")
    if not isinstance(rows, list):
        raise GoldensetError("golden set must contain an items list")
    return [_item_from_mapping(row, index) for index, row in enumerate(rows, start=1)]


def check_structure(items: Sequence[GoldensetItem]) -> None:
    """Enforce the size, mix and field rules of the golden set."""
    if len(items) < MIN_ITEMS:
        raise GoldensetError(
            f"golden set must contain at least {MIN_ITEMS} items, got {len(items)}"
        )

    seen: set[str] = set()
    for item in items:
        if item.id in seen:
            raise GoldensetError(f"duplicate item id {item.id!r}")
        seen.add(item.id)
        if item.use_case not in USE_CASES:
            raise GoldensetError(f"{item.id}: unknown use_case {item.use_case!r}")
        if item.difficulty not in DIFFICULTIES:
            raise GoldensetError(f"{item.id}: unknown difficulty {item.difficulty!r}")
        if item.confidence not in CONFIDENCES:
            raise GoldensetError(f"{item.id}: unknown confidence {item.confidence!r}")
        if item.difficulty == "not_in_corpus":
            if item.answerable:
                raise GoldensetError(f"{item.id}: not_in_corpus item must not be answerable")
            if item.expected_sources:
                raise GoldensetError(f"{item.id}: not_in_corpus item must not name sources")
        elif not item.answerable:
            raise GoldensetError(f"{item.id}: only not_in_corpus items may be unanswerable")
        if item.answerable and not item.expected_sources:
            raise GoldensetError(f"{item.id}: answerable item needs expected_sources")
        if item.use_case != "UC-2" and (item.expected_judgments or item.expected_deadline):
            raise GoldensetError(
                f"{item.id}: expected_judgments and expected_deadline are UC-2 fields"
            )
        if len(set(item.expected_judgments)) != len(item.expected_judgments):
            raise GoldensetError(f"{item.id}: duplicate entry in expected_judgments")
    counts = {
        difficulty: sum(item.difficulty == difficulty for item in items)
        for difficulty in DIFFICULTIES
    }
    if counts["contested"] < MIN_CONTESTED:
        raise GoldensetError(
            f"need at least {MIN_CONTESTED} contested items, got {counts['contested']}"
        )
    if counts["paraphrase"] < MIN_PARAPHRASE:
        raise GoldensetError(
            f"need at least {MIN_PARAPHRASE} paraphrase items, got {counts['paraphrase']}"
        )
    if counts["not_in_corpus"] < MIN_NOT_IN_CORPUS:
        raise GoldensetError(
            f"need at least {MIN_NOT_IN_CORPUS} not_in_corpus items, got {counts['not_in_corpus']}"
        )


def check_law_source(source: ExpectedSource, chunks: Sequence[LawChunk]) -> str:
    """Verify that the phrase sits in the named article of the named law."""
    if source.type != "law":
        raise GoldensetError(f"expected a law source, got {source.type!r}")
    if not source.law_name or not source.article_number:
        raise GoldensetError("law source needs law_name and article_number")
    law_chunks = [chunk for chunk in chunks if chunk.law_name == source.law_name]
    if not law_chunks:
        raise GoldensetError(f"law not in the store: {source.law_name}")
    phrase = normalize(source.distinctive_phrase)
    if not phrase:
        raise GoldensetError("distinctive_phrase is empty after normalization")
    heading = "الماده" + normalize(source.article_number).replace(" ", "")
    for chunk in law_chunks:
        text = normalize(chunk.text)
        if text.replace(" ", "").startswith(heading) and phrase in text:
            return f"law {source.law_name} art {source.article_number}"
    raise GoldensetError(
        f"phrase not found in {source.law_name} article {source.article_number}: "
        f"{source.distinctive_phrase!r}"
    )


def _judgment_text(case_number: str, lookup: JudgmentLookup) -> str:
    """Return the stored text of a judgment, or raise when it is malformed or absent."""
    if not _CASE_NUMBER.fullmatch(case_number):
        raise GoldensetError(f"{case_number!r}: case_number must be <number>/<year_ah>")
    text = lookup(case_number)
    if text is None:
        raise GoldensetError(f"judgment not in the database: {case_number}")
    return text


def check_judgment_source_db(source: ExpectedSource, lookup: JudgmentLookup) -> str:
    """Verify that the phrase exists in the database text of the named judgment."""
    if source.type != "judgment":
        raise GoldensetError(f"expected a judgment source, got {source.type!r}")
    if not source.case_number:
        raise GoldensetError("judgment source needs case_number")
    phrase = normalize(source.distinctive_phrase)
    if not phrase:
        raise GoldensetError("distinctive_phrase is empty after normalization")
    if phrase not in normalize(_judgment_text(source.case_number, lookup)):
        raise GoldensetError(
            f"phrase not found in judgment {source.case_number}: {source.distinctive_phrase!r}"
        )
    return f"judgment {source.case_number} (database text)"


def check_expected_judgments(item: GoldensetItem, lookup: JudgmentLookup) -> list[str]:
    """Verify that every similar judgment the item lists is in the database."""
    for case_number in item.expected_judgments:
        _judgment_text(case_number, lookup)
    return [f"expected_judgment {case_number} exists" for case_number in item.expected_judgments]


def check_expected_deadline(item: GoldensetItem) -> str:
    """Recompute the deadline with the tool's own function; both due dates must match."""
    deadline = item.expected_deadline
    if deadline is None:
        raise GoldensetError(f"{item.id}: no expected_deadline to check")
    if normalize(deadline.event_date) not in normalize(item.question_ar):
        raise GoldensetError(f"{item.id}: question does not state event_date {deadline.event_date}")
    if deadline.business_days and deadline.unit != "days":
        raise GoldensetError(f"{item.id}: business_days needs unit days")
    try:
        result = compute(
            DeadlineInput(
                event_date=deadline.event_date,
                period=deadline.period,
                unit=deadline.unit,  # type: ignore[arg-type]  # pydantic validates the value
                calendar=deadline.calendar,  # type: ignore[arg-type]
                business_days=deadline.business_days,
            ),
            load_holidays(),
        )
    except (ValueError, OverflowError) as exc:
        raise GoldensetError(f"{item.id}: expected_deadline cannot be computed: {exc}") from exc
    computed = (result["due_date_hijri"], result["due_date_gregorian"])
    if computed != (deadline.due_date_hijri, deadline.due_date_gregorian):
        raise GoldensetError(
            f"{item.id}: expected_deadline is {deadline.due_date_hijri} / "
            f"{deadline.due_date_gregorian} but compute gives {computed[0]} / {computed[1]}"
        )
    return (
        f"deadline {deadline.event_date} + {deadline.period} {deadline.unit} "
        f"({deadline.calendar}) = {computed[0]} / {computed[1]}"
    )


def validate_items(
    items: Sequence[GoldensetItem],
    chunks: Sequence[LawChunk],
    lookup: JudgmentLookup,
) -> list[str]:
    """Run every check and return one proof line per source, judgment and deadline."""
    check_structure(items)
    proofs: list[str] = []
    for item in items:
        label = f"{item.id} {item.use_case} {item.difficulty}"
        for source in item.expected_sources:
            if source.type == "law":
                proof = check_law_source(source, chunks)
            else:
                proof = check_judgment_source_db(source, lookup)
            proofs.append(f"{label} {proof} :: {source.distinctive_phrase}")
        proofs.extend(f"{label} {proof}" for proof in check_expected_judgments(item, lookup))
        if item.expected_deadline is not None:
            proofs.append(f"{label} {check_expected_deadline(item)}")
    return proofs
