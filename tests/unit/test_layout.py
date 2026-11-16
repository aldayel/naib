"""Reading-order reconstruction, tested with synthetic line geometry (no PDF needed)."""

import pytest

from naib.ingest.layout import (
    VisualLine,
    clean_line,
    fix_parentheses,
    group_paragraphs,
    logical_paragraphs,
    split_document,
)

LEFT, RIGHT = 50.0, 550.0


def line(text: str, y: float, page: int = 0, short: bool = False) -> VisualLine:
    """A full-width line, or a short right-aligned leftover line when ``short``."""
    return VisualLine(page, y, 400.0 if short else LEFT, RIGHT, text)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "fixed"),
    [
        (")حوالة بنكية(", "(حوالة بنكية)"),
        ("(58/1)", "(58/1)"),
        ("رقم (627) وقرر )م( ثم", "رقم (627) وقرر (م) ثم"),
        (")م( ثم (30)", "(م) ثم (30)"),
        ("بدون أقواس", "بدون أقواس"),
        ("قوس واحد ) فقط", "قوس واحد ) فقط"),
    ],
)
def test_fix_parentheses(raw: str, fixed: str) -> None:
    assert fix_parentheses(raw) == fixed


@pytest.mark.unit
def test_clean_line_separates_digits_glued_to_arabic_words() -> None:
    assert clean_line("لعام1444 هـ") == "لعام 1444 هـ"
    assert clean_line("المادة30من") == "المادة 30 من"


@pytest.mark.unit
def test_lines_of_a_paragraph_are_reversed() -> None:
    # Printed top to bottom: last line first, short first line at the bottom.
    visual = [line("الثالث", 100), line("الثاني", 117), line("الأول", 134, short=True)]

    assert logical_paragraphs(visual) == ["الأول الثاني الثالث"]


@pytest.mark.unit
def test_short_line_closes_a_paragraph() -> None:
    visual = [
        line("أ2", 100),
        line("أ1", 117, short=True),
        line("ب2", 134),
        line("ب1", 151, short=True),
    ]

    assert logical_paragraphs(visual) == ["أ1 أ2", "ب1 ب2"]


@pytest.mark.unit
def test_vertical_gap_closes_a_paragraph() -> None:
    visual = [line("أ2", 100), line("أ1", 117), line("ب2", 200), line("ب1", 217)]

    assert [len(group) for group in group_paragraphs(visual)] == [2, 2]


@pytest.mark.unit
def test_page_boundary_closes_a_paragraph_and_keeps_page_order() -> None:
    visual = [
        line("ص1-ب", 700),
        line("ص1-أ", 717),
        line("ص2-ب", 40, page=1),
        line("ص2-أ", 57, page=1),
    ]

    assert logical_paragraphs(visual) == ["ص1-أ ص1-ب", "ص2-أ ص2-ب"]


@pytest.mark.unit
def test_heading_is_its_own_paragraph() -> None:
    visual = [line("الوقائع", 100, short=True), line("نص2", 117), line("نص1", 134)]

    assert logical_paragraphs(visual) == ["الوقائع", "نص1 نص2"]


@pytest.mark.unit
def test_repeated_paragraph_is_kept_once() -> None:
    visual = [line("مكرر", 100, short=True), line("مكرر", 150, short=True)]

    assert logical_paragraphs(visual) == ["مكرر"]


@pytest.mark.unit
def test_split_document_finds_header_summary_and_body() -> None:
    visual = [
        line("حكم المحكمة التجارية في القضية رقم 1 لعام 1444 هـ", 40),
        line("القانون التجاري", 60),
        line("المجال القانوني:", 62),
        line("الوصف", 100, short=True),
        line("ملخص", 120, short=True),
        line("النص الكامل", 150, short=True),
        line("متن", 170, short=True),
    ]

    parts = split_document(visual)

    assert parts.title.startswith("حكم المحكمة التجارية")
    assert [item.text for item in parts.header] == ["القانون التجاري", "المجال القانوني:"]
    assert [item.text for item in parts.summary] == ["ملخص"]
    assert [item.text for item in parts.body] == ["متن"]
    assert parts.has_full_text_heading
