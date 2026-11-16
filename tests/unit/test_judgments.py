# mypy: disable-error-code="index,union-attr,arg-type,attr-defined,operator,no-any-return,no-untyped-call,unused-ignore"
"""Curation, metadata, outcome, sectioning and chunking rules, one test per rule."""

import itertools

import pytest

from naib.ingest.extract import Header
from naib.ingest.judgments import (
    MAX_CHUNK_WORDS,
    case_and_year,
    chunk_text,
    classify_outcome,
    curate,
    parse_parts,
    split_sections,
)
from naib.ingest.layout import DocumentParts, VisualLine

TITLE = "حكم المحكمة التجارية في القضية رقم 4470000001 لعام 1444 هـ"
COMMERCIAL = Header(legal_field="القانون التجاري", year="1444")


@pytest.mark.unit
def test_curate_keeps_commercial_field_from_commercial_court() -> None:
    assert curate(COMMERCIAL, TITLE, "نص الحكم").keep


@pytest.mark.unit
def test_curate_rejects_other_legal_field() -> None:
    decision = curate(Header(legal_field="القانون الجزائي"), TITLE, "نص")

    assert (decision.keep, decision.reason_code) == (False, "non_commercial_field")


@pytest.mark.unit
def test_curate_rejects_empty_body() -> None:
    assert curate(COMMERCIAL, TITLE, "  ").reason_code == "empty_text"


@pytest.mark.unit
def test_curate_rejects_commercial_field_without_commercial_court() -> None:
    decision = curate(COMMERCIAL, "حكم المحكمة العامة", "نظرت المحكمة العامة الدعوى")

    assert decision.reason_code == "non_commercial_court"


@pytest.mark.unit
def test_curate_template_without_legal_field_needs_commercial_title() -> None:
    assert curate(Header(), TITLE, "نص").keep
    assert curate(Header(), "تعميم إداري", "نص").reason_code == "no_legal_field"


@pytest.mark.unit
def test_year_comes_from_header_when_it_is_hijri() -> None:
    assert case_and_year(TITLE, Header(year="1443")) == ("4470000001", "1443")


@pytest.mark.unit
def test_gregorian_header_year_falls_back_to_title_year() -> None:
    assert case_and_year(TITLE, Header(year="2022")) == ("4470000001", "1444")


@pytest.mark.unit
def test_unreliable_years_are_rejected() -> None:
    title = "حكم المحكمة التجارية في القضية رقم 5 لعام 1499 هـ"

    assert case_and_year(title, Header(year=None)) is None
    assert case_and_year("بلا رقم", COMMERCIAL) is None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("ruling", "label"),
    [
        ("حكمت الدائرة بإلزام المدعى عليها بأن تدفع للمدعية مبلغا قدره ألف ريال", "accepted"),
        ("حكمت الدائرة برفض الدعوى", "rejected"),
        ("عدم قبول الدعوى لرفعها قبل أوانها", "rejected"),
        ("بإلزام المدعى عليها بدفع المبلغ ورفض ما عدا ذلك من طلبات", "partial"),
        ("حكمت الدائرة بعدم اختصاص المحكمة التجارية نوعيا", "dismissed_jurisdiction"),
        ("حكمت الدائرة بتأييد الحكم المستأنف", "other"),
        ("وصلى الله وسلم على نبينا محمد", "unknown"),
        ("", "unknown"),
    ],
)
def test_classify_outcome(ruling: str, label: str) -> None:
    assert classify_outcome(ruling) == label


@pytest.mark.unit
def test_explicit_headings_define_sections() -> None:
    sections, source = split_sections(
        ["الوقائع", "وقائع الدعوى", "الأسباب", "سبب أول", "سبب ثان", "نص الحكم", "حكمت الدائرة"]
    )

    assert source == "explicit"
    assert sections == {
        "facts": ["وقائع الدعوى"],
        "reasons": ["سبب أول", "سبب ثان"],
        "ruling": ["حكمت الدائرة"],
    }


@pytest.mark.unit
def test_fallback_splits_one_paragraph_by_markers() -> None:
    facts = "تتلخص وقائع هذه الدعوى في أن المدعية تقدمت بلائحة دعوى " + "تفاصيل " * 30
    text = (
        facts
        + "ولما كانت الدعوى من اختصاص الدائرة فإنها تنتهي إلى ذلك "
        + "حكمت الدائرة برفض الدعوى"
    )

    sections, source = split_sections([text])

    assert source == "fallback"
    assert sections["facts"][0].startswith("تتلخص وقائع")
    assert sections["reasons"][0].startswith("ولما كانت")
    assert sections["ruling"] == ["حكمت الدائرة برفض الدعوى"]


@pytest.mark.unit
def test_fallback_without_markers_is_all_facts() -> None:
    sections, _ = split_sections(["نص بلا علامات واضحة على الإطلاق"])

    assert list(sections) == ["facts"]


@pytest.mark.unit
def test_chunks_are_exact_substrings_within_the_word_limit() -> None:
    text = "\n".join(f"فقرة رقم {i} " + "كلمة " * 90 + "انتهت." for i in range(12))

    chunks = chunk_text(text)

    assert len(chunks) > 1
    for chunk in chunks:
        assert text[chunk.char_start : chunk.char_end] == chunk.text
        assert len(chunk.text.split()) <= MAX_CHUNK_WORDS
    assert chunks[0].char_start == 0
    assert chunks[-1].char_end == len(text.rstrip())


@pytest.mark.unit
def test_chunks_overlap_and_cover_the_text() -> None:
    text = " ".join(f"جملة{i} " + "حشو " * 20 + "تمت." for i in range(40))

    chunks = chunk_text(text)

    for previous, current in itertools.pairwise(chunks):
        assert current.char_start <= previous.char_end  # no gap between chunks
        assert current.char_start > previous.char_start


@pytest.mark.unit
def test_short_text_is_one_chunk_and_empty_text_is_none() -> None:
    assert [c.text for c in chunk_text("نص قصير.")] == ["نص قصير."]
    assert chunk_text("   ") == []


def _lines(texts: list[str]) -> tuple[VisualLine, ...]:
    return tuple(VisualLine(0, 100.0 + 40 * i, 400.0, 550.0, text) for i, text in enumerate(texts))


@pytest.mark.unit
def test_parse_parts_builds_a_pseudonymized_sectioned_judgment() -> None:
    parts = DocumentParts(
        title=TITLE,
        header=_lines(["القانون التجاري", "المجال القانوني:", "1444 السنة:"]),
        summary=_lines(["دعوى مطالبة بثمن بضاعة أمام المحكمة التجارية بالرياض."]),
        body=_lines(
            [
                "الوقائع",
                "تقدم وكيل المدعية/ سلطان بن فهد الدوسري بلائحة دعوى ضد مؤسسة النخلة الذهبية للتجارة.",
                "الأسباب",
                "استنادا إلى المادة (30) من نظام المحاكم التجارية.",
                "نص الحكم",
                "حكمت الدائرة بإلزام المدعى عليها بأن تدفع للمدعية مبلغا قدره ألف ريال.",
            ]
        ),
        has_full_text_heading=True,
    )

    parsed = parse_parts(parts)

    assert not hasattr(parsed, "reason_code")
    assert (parsed.case_number, parsed.year_ah) == ("4470000001", "1444")  # type: ignore[union-attr]
    assert parsed.outcome == "accepted"  # type: ignore[union-attr]
    assert parsed.court == "المحكمة التجارية بالرياض"  # type: ignore[union-attr]
    assert set(parsed.sections) == {"summary", "facts", "reasons", "ruling"}  # type: ignore[union-attr]
    facts = parsed.sections["facts"]  # type: ignore[union-attr]
    assert "سلطان" not in facts and "النخلة الذهبية" not in facts
    assert "شخص [أ]" in facts and "مؤسسة [أ]" in facts


@pytest.mark.unit
@pytest.mark.parametrize(
    ("matched", "article", "expected"),
    [
        ("المادة (1/16)", "1", 16),
        ("المادة (١/٢٠٠)", "1", 200),
        ("المادة (78 / 1)", "78", 78),
        ("المادة (١١٠/١)", "110", 110),
        ("المادة 57/2", "57", 57),
        ("المادة (٢/٢٩)", "2", 29),
        ("المادة (16)", "16", 16),
        ("المادة السادسة عشرة", "السادسة عشرة", 16),
        ("المادة (5/5)", "5", 5),
    ],
)
def test_article_and_paragraph_written_with_a_slash(
    matched: str, article: str, expected: int
) -> None:
    from naib.ingest.judgments import article_from_citation

    assert article_from_citation(matched, article) == expected


@pytest.mark.unit
def test_citation_of_an_article_the_law_does_not_have_is_dropped() -> None:
    from naib.ingest.judgments import citation_edges_in
    from naib.ingest.laws import AliasTable
    from naib.text.normalize import normalize

    law = "نظام المحاكم التجارية"
    aliases = AliasTable({normalize(law): law}, {law: (law,)})
    reasons = "واستنادا إلى المادة ٧٨٢ من نظام المحاكم التجارية، وإلى المادة (30) من نظام المحاكم التجارية."
    known = {normalize(law): set(range(1, 97))}

    edges = citation_edges_in({"reasons": reasons}, aliases, known)
    unchecked = citation_edges_in({"reasons": reasons}, aliases)

    assert [edge.article_number for edge in edges] == [30]
    assert sorted(edge.article_number or 0 for edge in unchecked) == [30, 782]
