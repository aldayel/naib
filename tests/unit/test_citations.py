import pytest

from naib.ingest.citations import (
    Citation,
    _normalize_with_offsets,
    extract_citation_matches,
    extract_citations,
)
from naib.text.normalize import normalize


@pytest.mark.unit
def test_extracts_numeric_article_with_law() -> None:
    citations = extract_citations(
        "واستنادا لما ورد في الفقرة الأولى من المادة (30) من نظام المحاكم التجارية."
    )

    assert Citation(article="30", law="نظام المحاكم التجارية") in citations


@pytest.mark.unit
def test_extracts_arabic_ordinal_article_with_law() -> None:
    citations = extract_citations(
        "المادة الثامنة والسبعين من نظام المحاكم التجارية الصادر بالمرسوم الملكي."
    )

    assert Citation(article="78", law="نظام المحاكم التجارية") in citations


@pytest.mark.unit
def test_extracts_compound_article_number() -> None:
    citations = extract_citations("واستنادا في ذلك لنص المادة (2/29) من نظام الإثبات.")

    assert Citation(article="2/29", law="نظام الإثبات") in citations


@pytest.mark.unit
def test_extracts_two_articles_from_dual_form() -> None:
    citations = extract_citations("المادتين (5) و (6) من نظام الشركات.")

    assert Citation(article="5", law="نظام الشركات") in citations
    assert Citation(article="6", law="نظام الشركات") in citations


@pytest.mark.unit
def test_extracts_executive_regulation_article() -> None:
    citations = extract_citations("بموجب المادة تسعين من اللائحة التنفيذية للمحاكم التجارية.")

    assert Citation(article="90", law="اللائحة التنفيذية للمحاكم التجارية") in citations


@pytest.mark.unit
def test_ignores_contract_article_without_a_law_name() -> None:
    citations = extract_citations("المادة 7 من العقد تنص على غرامة التأخير.")

    assert citations == []


@pytest.mark.unit
def test_stops_law_name_before_following_prose() -> None:
    citations = extract_citations(
        "المادة 30 من نظام المحاكم التجارية فقد قررت الدائرة السير في الدعوى."
    )

    assert citations == [Citation(article="30", law="نظام المحاكم التجارية")]


@pytest.mark.unit
def test_keeps_the_full_executive_regulation_name() -> None:
    citations = extract_citations(
        "المادة 164 من اللائحة التنفيذية لنظام المحاكم التجارية على: يجب على المحكمة."
    )

    assert citations == [
        Citation(
            article="164",
            law="اللائحة التنفيذية لنظام المحاكم التجارية",
        )
    ]


@pytest.mark.unit
def test_stops_law_name_before_a_latin_comma() -> None:
    citations = extract_citations("المادة 30 من نظام المحاكم التجارية, وبسؤال وكيل المدعي.")

    assert citations == [Citation(article="30", law="نظام المحاكم التجارية")]


@pytest.mark.unit
def test_ignores_a_law_phrase_without_a_known_name() -> None:
    citations = extract_citations(
        "المادة 11 من نظام فضلا عن كون مسألة تحرير الدعوى من المسائل الأولية."
    )

    assert citations == []


@pytest.mark.unit
def test_extracts_article_with_prepositional_lam() -> None:
    citations = extract_citations("طبقا للمادة (51) من اللائحة التنفيذية لنظام المحاكم التجارية.")

    assert citations == [
        Citation(
            article="51",
            law="اللائحة التنفيذية لنظام المحاكم التجارية",
        )
    ]


@pytest.mark.unit
def test_uses_the_law_before_the_article_when_no_law_follows() -> None:
    citations = extract_citations(
        "تطبق الدائرة أحكام اللائحة التنفيذية لنظام المحاكم التجارية، لاسيما المادة (51) "
        "التي توجب إقامة بعض الدعاوى. وفقا للمادة (21) من نظام الإثبات."
    )

    assert (
        Citation(
            article="51",
            law="اللائحة التنفيذية لنظام المحاكم التجارية",
        )
        in citations
    )
    assert Citation(article="21", law="نظام الإثبات") in citations
    assert Citation(article="51", law="نظام الإثبات") not in citations


@pytest.mark.unit
def test_does_not_borrow_a_law_from_the_next_sentence() -> None:
    citations = extract_citations(
        "المادة (51) التي توجب إقامة بعض الدعاوى. وفقا للمادة (21) من نظام الإثبات."
    )

    assert citations == [Citation(article="21", law="نظام الإثبات")]


@pytest.mark.unit
def test_does_not_borrow_a_previous_law_when_a_different_law_follows() -> None:
    citations = extract_citations(
        "وفق الأحكام الواردة في الباب العاشر من نظام الشركات، وحيث نصت المادة (10) من نظام السجل"
    )

    assert citations == []


@pytest.mark.unit
def test_does_not_borrow_a_law_from_a_previous_article() -> None:
    citations = extract_citations(
        "المادة 30 من نظام المحاكم التجارية قررت الدائرة السير في الدعوى حضوريا "
        "وفيها حضر وكيل المدعي بموجب الوكالة رقم (432878883) ولم يحضر من يمثل المدعى عليها "
        "باشرت فيها جلسة الأسباب والمسائل الأولية يتم في الجلسة التحضيرية وفقا للمادة (90)"
    )

    assert citations == [Citation(article="30", law="نظام المحاكم التجارية")]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "واستنادا لما ورد في الفقرة الأولى من المادة (30) من نظام المرافعات "
            "الفقرة ب إذا حصل الملتمس على تنفيذ الحكم.",
            [Citation(article="30", law="نظام المرافعات")],
        ),
        (
            "بموجب المادة (7) من نظام المحكمة التجارية على: إذا تبلغ المدعى عليه.",
            [Citation(article="7", law="نظام المحكمة التجارية")],
        ),
        (
            "وفقا للمادة (5) من نظام المحاكم التجارية فقد قررت الدائرة السير في الدعوى.",
            [Citation(article="5", law="نظام المحاكم التجارية")],
        ),
        (
            "المادة (11) من نظام فضلا عن كون مسألة تحرير الدعوى من المسائل الأولية.",
            [],
        ),
        (
            "المادة (10) من نظام المحاكم التجارية بثبوت المبلغ المطالب به.",
            [Citation(article="10", law="نظام المحاكم التجارية")],
        ),
    ],
)
def test_five_law_name_boundary_examples(text: str, expected: list[Citation]) -> None:
    assert extract_citations(text) == expected


# ---- spelling variants: the patterns are built with the shared normalize() -----------------

COMMERCIAL_COURTS = "نظام المحاكم التجارية"
# "المادة" written with Arabic presentation forms, as the judgment PDFs extract it.
PRESENTATION_ARTICLE = "ﺍﻟﻤﺎﺩﺓ"
# Real text of article 30 of نظام المحاكم التجارية (see test_citation_gate.py); it has diacritics.
ARTICLE_30 = (
    "المادة الثلاثون\n1- إذا تبلغ المدعى عليه لشخصه أو وكليه، أو حضر أي منهما في أي جلسة أمام "
    "المحكمة، أو قدم مذكرة بدفاعه، عُدَّت الخصومة حضورية، ولو تخلف بعد ذلك."
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "expected"),
    [
        # teh marbuta written as heh, in the article word and in the law name
        ("وفقا للماده (30) من نظام المحاكم التجاريه.", Citation("30", COMMERCIAL_COURTS)),
        # shadda and tatweel inside the article word
        ("استنادا إلى المــادّة (30) من نظام المحاكم التجارية.", Citation("30", COMMERCIAL_COURTS)),
        # hamza dropped from the law name
        ("واستنادا لنص المادة (2/29) من نظام الاثبات.", Citation("2/29", "نظام الإثبات")),
        # Arabic-Indic digits
        ("وفقا للمادة (٣٠) من نظام المحاكم التجارية.", Citation("30", COMMERCIAL_COURTS)),
        # ordinal written with heh, article word with heh
        ("الماده الثامنه والسبعين من نظام المحاكم التجارية.", Citation("78", COMMERCIAL_COURTS)),
        # dual form, law name written with heh
        ("المادتين (5) و (6) من نظام الشركات المهنيه.", Citation("5", "نظام الشركات المهنية")),
        # presentation forms
        (
            f"{PRESENTATION_ARTICLE} (30) من نظام المحاكم التجارية.",
            Citation("30", COMMERCIAL_COURTS),
        ),
    ],
)
def test_spelling_variants_are_matched(text: str, expected: Citation) -> None:
    assert expected in extract_citations(text)


@pytest.mark.unit
def test_a_word_that_only_contains_the_article_letters_is_not_an_article() -> None:
    # After normalization "اعتماده" ends with the letters of "مادة".
    assert extract_citations("وبعد اعتماده (5) من نظام الشركات.") == []


@pytest.mark.unit
def test_an_attached_particle_before_the_article_word_still_matches() -> None:
    citations = extract_citations("عملا بالمادة (30) من نظام المحاكم التجارية.")

    assert citations == [Citation("30", COMMERCIAL_COURTS)]


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "matched"),
    [
        # whitespace runs and a newline before the citation shift normalized positions
        ("حيث   إن\n\nالدائرة  تستند إلى المادة (30) من نظام المحاكم التجارية.", "المادة (30)"),
        # removed characters (tatweel, shadda) before and inside the match
        ("وحيـــث إنّ المــادّة (30) من نظام المحاكم التجارية.", "المــادّة (30)"),
        # a variant spelling is reported as it was written
        ("طبقا للماده (٣٠) من نظام المحاكم التجارية.", "للماده (٣٠)"),
        # a lam-alef ligature (one character, two after NFKC) before the match
        (f"ﻻ تخالف {PRESENTATION_ARTICLE} (30) من نظام المحاكم التجارية.", None),
    ],
)
def test_matched_text_and_offset_refer_to_the_original_text(text: str, matched: str | None) -> None:
    (match,) = extract_citation_matches(text)

    assert match.citation == Citation("30", COMMERCIAL_COURTS)
    assert text[match.char_offset : match.char_offset + len(match.matched_text)] == (
        match.matched_text
    )
    assert match.matched_text == (matched or f"{PRESENTATION_ARTICLE} (30)")


@pytest.mark.unit
@pytest.mark.parametrize(
    "text",
    [
        ARTICLE_30,
        "  حيث   إن\n\nالمــادّة (٣٠)\tمن نظام المحاكم التجارية  ",
        f"ﻻ {PRESENTATION_ARTICLE}   (30)",
        "ـــ",
        "",
    ],
)
def test_offset_normalizer_produces_exactly_the_shared_normalization(text: str) -> None:
    normalized = _normalize_with_offsets(text)

    assert normalized.text == normalize(text)
    assert len(normalized.starts) == len(normalized.ends) == len(normalized.text)
    assert list(normalized.starts) == sorted(normalized.starts)
