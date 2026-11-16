"""Tests for the golden-set validator.

The validator is the gate that keeps the evaluation set honest: every item must
name a real source and every distinctive phrase must exist in that source after
Arabic normalization. These tests exercise the rules with in-memory data so they
do not need the corpus on disk or the database: the judgment store is a dict.
"""

from dataclasses import replace
from pathlib import Path

import pytest

from naib.eval.goldenset import (
    ExpectedDeadline,
    ExpectedSource,
    GoldensetError,
    GoldensetItem,
    LawChunk,
    check_expected_deadline,
    check_expected_judgments,
    check_judgment_source_db,
    check_law_source,
    check_structure,
    load_items,
    load_law_chunks,
    validate_items,
)


def make_item(number: int, **overrides: object) -> GoldensetItem:
    source = ExpectedSource(
        type="law",
        law_name="نظام الشركات",
        article_number="الثانية",
        distinctive_phrase="الشركة كيان قانوني",
    )
    fields: dict[str, object] = {
        "id": f"GS-{number:03d}",
        "use_case": "UC-1",
        "question_ar": "سؤال",
        "expected_sources": (source,),
        "answerable": True,
        "difficulty": "easy",
        "confidence": "high",
        "author": "test",
        "notes": "",
    }
    fields.update(overrides)
    return GoldensetItem(**fields)  # type: ignore[arg-type]


def make_set() -> list[GoldensetItem]:
    """Forty items: 8 contested, 8 paraphrase, 6 not_in_corpus, 18 easy."""
    items = [make_item(number) for number in range(1, 41)]
    for index in range(0, 8):
        items[index] = replace(items[index], difficulty="contested")
    for index in range(8, 16):
        items[index] = replace(items[index], difficulty="paraphrase")
    for index in range(16, 22):
        items[index] = replace(
            items[index],
            difficulty="not_in_corpus",
            answerable=False,
            expected_sources=(),
        )
    return items


CHUNKS = [
    LawChunk(
        law_name="نظام الشركات",
        article_number="الثانية",
        text="المادة الثانية\nتعريف الشركة:\nالشركة كيان قانوني يؤسس وفقاً لأحكام النظام.",
    ),
    LawChunk(
        law_name="نظام الشركات",
        article_number="الثالثة",
        text="المادة الثالثة\nنص آخر لا علاقة له بالتعريف.",
    ),
]


# Real ruling line of pilot judgment 10096/1443, as stored in the database.
JUDGMENTS = {"10096/1443": "الأسباب: ...\nحكمت الدائرة: بعدم قبول هذه الدعوى."}

JUDGMENT_SOURCE = ExpectedSource(
    type="judgment",
    case_number="10096/1443",
    distinctive_phrase="حكمت الدائرة: بعدم قبول هذه الدعوى",
)

# 1448-05-10 AH is Wednesday 2026-10-21; ten days later is a Saturday, so the due
# date rolls forward to Sunday. Values are the output of compute_deadline.compute.
DEADLINE = ExpectedDeadline(
    event_date="1448-05-10",
    period=10,
    unit="days",
    calendar="hijri",
    due_date_hijri="1448-05-21",
    due_date_gregorian="2026-11-01",
)


def make_brief(**overrides: object) -> GoldensetItem:
    fields: dict[str, object] = {
        "use_case": "UC-2",
        "question_ar": "حُدد يوم 1448-05-10هـ موعداً لتسليم صورة نسخة الحكم؛ ما آخر يوم للاستئناف؟",
        "expected_judgments": ("10096/1443",),
        "expected_deadline": DEADLINE,
    }
    fields.update(overrides)
    return make_item(1, **fields)


@pytest.mark.unit
def test_accepts_forty_items_with_the_required_mix() -> None:
    check_structure(make_set())


@pytest.mark.unit
def test_accepts_more_than_forty_items() -> None:
    check_structure([*make_set(), make_item(41)])


@pytest.mark.unit
def test_rejects_thirty_nine_items() -> None:
    with pytest.raises(GoldensetError, match="40"):
        check_structure(make_set()[:-1])


@pytest.mark.unit
def test_rejects_duplicate_ids() -> None:
    items = make_set()
    items[1] = replace(items[1], id=items[0].id)

    with pytest.raises(GoldensetError, match="duplicate"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_answerable_item_without_a_source() -> None:
    items = make_set()
    items[0] = replace(items[0], expected_sources=())

    with pytest.raises(GoldensetError, match="expected_sources"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_not_in_corpus_item_marked_answerable() -> None:
    items = make_set()
    items[16] = replace(items[16], answerable=True)

    with pytest.raises(GoldensetError, match="not_in_corpus"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_unknown_use_case() -> None:
    items = make_set()
    items[0] = replace(items[0], use_case="UC-4")

    with pytest.raises(GoldensetError, match="use_case"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_unknown_difficulty() -> None:
    items = make_set()
    items[0] = replace(items[0], difficulty="hard")

    with pytest.raises(GoldensetError, match="difficulty"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_too_few_contested_items() -> None:
    items = make_set()
    items[0] = replace(items[0], difficulty="easy")

    with pytest.raises(GoldensetError, match="contested"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_too_few_paraphrase_items() -> None:
    items = make_set()
    items[8] = replace(items[8], difficulty="easy")

    with pytest.raises(GoldensetError, match="paraphrase"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_too_few_not_in_corpus_items() -> None:
    items = make_set()
    items[16] = make_item(17, difficulty="easy")

    with pytest.raises(GoldensetError, match="not_in_corpus"):
        check_structure(items)


@pytest.mark.unit
def test_law_source_matches_phrase_after_normalization() -> None:
    source = ExpectedSource(
        type="law",
        law_name="نظام الشركات",
        article_number="الثانية",
        distinctive_phrase="الشركة كيان قانوني يؤسس وفقا لاحكام النظام",
    )

    proof = check_law_source(source, CHUNKS)

    assert "نظام الشركات" in proof
    assert "الثانية" in proof


@pytest.mark.unit
def test_law_source_rejects_phrase_from_another_article() -> None:
    source = ExpectedSource(
        type="law",
        law_name="نظام الشركات",
        article_number="الثانية",
        distinctive_phrase="نص آخر لا علاقة له بالتعريف",
    )

    with pytest.raises(GoldensetError, match="الثانية"):
        check_law_source(source, CHUNKS)


@pytest.mark.unit
def test_law_source_rejects_unknown_law() -> None:
    source = ExpectedSource(
        type="law",
        law_name="نظام العمل",
        article_number="الأولى",
        distinctive_phrase="نص",
    )

    with pytest.raises(GoldensetError, match="not in the store"):
        check_law_source(source, CHUNKS)


@pytest.mark.unit
def test_law_source_rejects_missing_phrase() -> None:
    source = ExpectedSource(
        type="law",
        law_name="نظام الشركات",
        article_number="الثانية",
        distinctive_phrase="عبارة غير موجودة",
    )

    with pytest.raises(GoldensetError, match="phrase"):
        check_law_source(source, CHUNKS)


@pytest.mark.unit
def test_rejects_unknown_confidence() -> None:
    items = make_set()
    items[0] = replace(items[0], confidence="low")

    with pytest.raises(GoldensetError, match="confidence"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_brief_fields_on_a_research_question() -> None:
    items = make_set()
    items[0] = replace(items[0], expected_judgments=("10096/1443",))

    with pytest.raises(GoldensetError, match="UC-2"):
        check_structure(items)


@pytest.mark.unit
def test_rejects_duplicate_expected_judgments() -> None:
    items = make_set()
    items[0] = replace(items[0], use_case="UC-2", expected_judgments=("10096/1443", "10096/1443"))

    with pytest.raises(GoldensetError, match="duplicate"):
        check_structure(items)


@pytest.mark.unit
def test_judgment_source_matches_database_text_after_normalization() -> None:
    proof = check_judgment_source_db(JUDGMENT_SOURCE, JUDGMENTS.get)

    assert "10096/1443" in proof


@pytest.mark.unit
def test_judgment_source_rejects_a_case_missing_from_the_database() -> None:
    source = replace(JUDGMENT_SOURCE, case_number="10096/1444")

    with pytest.raises(GoldensetError, match="not in the database"):
        check_judgment_source_db(source, JUDGMENTS.get)


@pytest.mark.unit
def test_judgment_source_rejects_a_phrase_the_text_does_not_contain() -> None:
    source = replace(JUDGMENT_SOURCE, distinctive_phrase="حكمت الدائرة برفض الدعوى")

    with pytest.raises(GoldensetError, match="phrase not found"):
        check_judgment_source_db(source, JUDGMENTS.get)


@pytest.mark.unit
def test_judgment_source_rejects_a_malformed_case_number() -> None:
    source = replace(JUDGMENT_SOURCE, case_number="10096-1443")

    with pytest.raises(GoldensetError, match="case_number"):
        check_judgment_source_db(source, JUDGMENTS.get)


@pytest.mark.unit
def test_expected_judgments_must_exist_in_the_database() -> None:
    assert len(check_expected_judgments(make_brief(), JUDGMENTS.get)) == 1

    with pytest.raises(GoldensetError, match="99/1443"):
        check_expected_judgments(make_brief(expected_judgments=("99/1443",)), JUDGMENTS.get)


@pytest.mark.unit
def test_expected_deadline_matches_the_tool() -> None:
    proof = check_expected_deadline(make_brief())

    assert "1448-05-21" in proof
    assert "2026-11-01" in proof


@pytest.mark.unit
def test_expected_deadline_rejects_a_date_the_tool_does_not_give() -> None:
    # 1448-05-20 is the tenth day itself, a Saturday: the tool rolls it forward.
    wrong = replace(DEADLINE, due_date_hijri="1448-05-20", due_date_gregorian="2026-10-31")

    with pytest.raises(GoldensetError, match="compute gives 1448-05-21"):
        check_expected_deadline(make_brief(expected_deadline=wrong))


@pytest.mark.unit
def test_expected_deadline_needs_the_event_date_in_the_question() -> None:
    with pytest.raises(GoldensetError, match="event_date"):
        check_expected_deadline(make_brief(question_ar="ما آخر يوم للاستئناف؟"))


@pytest.mark.unit
def test_expected_deadline_rejects_an_unknown_unit() -> None:
    wrong = replace(DEADLINE, unit="weeks")

    with pytest.raises(GoldensetError, match="cannot be computed"):
        check_expected_deadline(make_brief(expected_deadline=wrong))


@pytest.mark.unit
def test_validate_items_returns_one_proof_per_source_judgment_and_deadline() -> None:
    items = make_set()
    items[0] = replace(
        make_brief(expected_sources=(*items[0].expected_sources, JUDGMENT_SOURCE)),
        difficulty="contested",
    )

    proofs = validate_items(items, CHUNKS, JUDGMENTS.get)

    sources = sum(len(item.expected_sources) for item in items)
    assert len(proofs) == sources + 2
    assert sum("expected_judgment 10096/1443 exists" in proof for proof in proofs) == 1
    assert sum("deadline 1448-05-10" in proof for proof in proofs) == 1


GOLDENSET_YAML = """
version: 1
items:
  - id: GS-900
    use_case: UC-2
    question_ar: "حُدد يوم 1448-05-10هـ موعداً لتسليم صورة نسخة الحكم؛ ما آخر يوم للاستئناف؟"
    expected_sources:
      - type: judgment
        case_number: "10096/1443"
        distinctive_phrase: "حكمت الدائرة: بعدم قبول هذه الدعوى"
    expected_judgments: ["10096/1443"]
    expected_deadline:
      event_date: "1448-05-10"
      period: 10
      unit: days
      calendar: hijri
      due_date_hijri: "1448-05-21"
      due_date_gregorian: "2026-11-01"
    answerable: true
    difficulty: easy
    confidence: medium
    author: "test"
"""


@pytest.mark.unit
def test_load_items_reads_the_brief_fields(tmp_path: Path) -> None:
    path = tmp_path / "goldenset.yaml"
    path.write_text(GOLDENSET_YAML, encoding="utf-8")

    (item,) = load_items(path)

    assert item.expected_judgments == ("10096/1443",)
    assert item.expected_deadline == DEADLINE


@pytest.mark.unit
def test_load_items_rejects_another_version(tmp_path: Path) -> None:
    path = tmp_path / "goldenset.yaml"
    path.write_text(GOLDENSET_YAML.replace("version: 1", "version: 0"), encoding="utf-8")

    with pytest.raises(GoldensetError, match="version"):
        load_items(path)


@pytest.mark.unit
def test_load_items_rejects_a_deadline_without_a_due_date(tmp_path: Path) -> None:
    path = tmp_path / "goldenset.yaml"
    text = GOLDENSET_YAML.replace('      due_date_gregorian: "2026-11-01"\n', "")
    path.write_text(text, encoding="utf-8")

    with pytest.raises(GoldensetError, match="due_date_gregorian"):
        load_items(path)


@pytest.mark.unit
def test_load_law_chunks_reads_every_file(tmp_path: Path) -> None:
    first = tmp_path / "laws.jsonl"
    second = tmp_path / "additions.jsonl"
    first.write_text(
        '{"law_name": "نظام الشركات", "article_number": "الثانية", "text": "المادة الثانية"}\n',
        encoding="utf-8",
    )
    second.write_text(
        '{"law_name": "نظام المحاكم التجارية", "article_number": null, "text": "نظام المحاكم التجارية"}\n',
        encoding="utf-8",
    )

    chunks = load_law_chunks([first, second])

    assert [chunk.law_name for chunk in chunks] == ["نظام الشركات", "نظام المحاكم التجارية"]
