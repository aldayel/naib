# mypy: disable-error-code="index,union-attr,arg-type"
"""One integration test group per tool, against the ``naib_test`` database (lexical mode)."""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from naib.agent.audit import fetch_source_text
from naib.store.models import CitationEdge, Judgment, JudgmentSection
from naib.text.normalize import normalize
from naib.tools.base import ToolContext
from naib.tools.registry import execute

pytestmark = pytest.mark.integration
COURTS_LAW = "نظام المحاكم التجارية"


def a_judgment(session: Session) -> Judgment:
    judgment = session.scalars(
        select(Judgment).where(Judgment.source_file.not_like("synthetic:%")).order_by(Judgment.id)
    ).first()
    if judgment is None:
        pytest.skip("no pilot PDFs available (knowledge-base/judgments_pilot is absent)")
    return judgment


# ---- search_law ----------------------------------------------------------------------
def test_search_law_finds_the_jurisdiction_article(ctx: ToolContext) -> None:
    result = execute(
        ctx, "search_law", {"query": "تختص المحكمة بالنظر في المنازعات", "law": COURTS_LAW}
    )

    numbers = [item["article_number"] for item in result.payload["results"]]
    assert 16 in numbers
    assert all(item["law_name"] == COURTS_LAW for item in result.payload["results"])
    first = result.payload["results"][0]
    assert first["text"].startswith(f'<source id="{first["source_id"]}">')
    assert set(result.sources) == {item["source_id"] for item in result.payload["results"]}


def test_search_law_hides_superseded_laws_unless_asked(ctx: ToolContext) -> None:
    default = execute(ctx, "search_law", {"query": "الشركة عقد يلتزم بمقتضاه شخصان", "k": 10})
    with_old = execute(
        ctx,
        "search_law",
        {"query": "الشركة عقد يلتزم بمقتضاه شخصان", "k": 10, "include_superseded": True},
    )

    assert all(item["status"] == "in_force" for item in default.payload["results"])
    assert any(item["status"] == "superseded" for item in with_old.payload["results"])


def test_search_law_is_deterministic_and_bounded(ctx: ToolContext) -> None:
    arguments = {"query": "الشيك البيانات الإلزامية", "k": 10}

    first, second = execute(ctx, "search_law", arguments), execute(ctx, "search_law", arguments)

    assert first.payload == second.payload
    assert len(first.payload["results"]) <= 10
    assert all(len(item["text"]) <= 760 for item in first.payload["results"])


def test_search_law_errors_are_structured(ctx: ToolContext) -> None:
    unknown = execute(ctx, "search_law", {"query": "شيك", "law": "نظام المحاكم"})
    nothing = execute(ctx, "search_law", {"query": "qqqzzzxxx"})

    assert unknown.error == "law_not_found" and COURTS_LAW in unknown.payload["suggestions"]
    assert nothing.error == "no_results"


# ---- get_article ---------------------------------------------------------------------
def test_get_article_returns_exact_text_through_an_alias(
    ctx: ToolContext, session: Session
) -> None:
    result = execute(ctx, "get_article", {"law": "نظام المحاكم التجاريه", "number": 30})

    item = result.payload["results"][0]
    assert (item["law_name"], item["article_number"], item["status"]) == (
        COURTS_LAW,
        30,
        "in_force",
    )
    assert normalize("عدت الخصومة حضورية") in normalize(item["text"])
    full = fetch_source_text(session, result.sources[item["source_id"]])
    assert full is not None and full.startswith("المادة الثلاثون")


def test_get_article_miss_suggests_nearby_articles(ctx: ToolContext) -> None:
    result = execute(ctx, "get_article", {"law": COURTS_LAW, "number": 999})

    assert result.error == "article_not_found"
    assert result.payload["nearby_articles"] == [36, 37, 38, 39, 40]


def test_get_article_unknown_law_suggests_names(ctx: ToolContext) -> None:
    result = execute(ctx, "get_article", {"law": "نظام الشركات الجديد", "number": 1})

    assert result.error == "law_not_found" and "نظام الشركات" in result.payload["suggestions"]


# ---- search_judgments ------------------------------------------------------------------
def test_search_judgments_returns_sectioned_passages(ctx: ToolContext, session: Session) -> None:
    a_judgment(session)
    result = execute(ctx, "search_judgments", {"query": "إلزام المدعى عليها بدفع مبلغ", "k": 5})

    items = result.payload["results"]
    assert 1 <= len(items) <= 5
    keys = [(item["case_number"], item["section"]) for item in items]
    assert len(keys) == len(set(keys))  # one passage per judgment section
    for item in items:
        assert item["section"] in ("summary", "facts", "reasons", "ruling")
        assert item["outcome"] in (
            "accepted",
            "rejected",
            "partial",
            "dismissed_jurisdiction",
            "other",
            "unknown",
        )
        assert result.sources[item["source_id"]].case_number == item["case_number"]


def test_search_judgments_filters_by_section_and_year(ctx: ToolContext, session: Session) -> None:
    a_judgment(session)
    ruling = execute(ctx, "search_judgments", {"query": "حكمت الدائرة", "section": "ruling"})
    future = execute(ctx, "search_judgments", {"query": "حكمت الدائرة", "year_from": 1460})

    assert {item["section"] for item in ruling.payload["results"]} == {"ruling"}
    assert future.error == "no_results"


def test_search_judgments_is_deterministic(ctx: ToolContext, session: Session) -> None:
    a_judgment(session)
    arguments = {"query": "عقد توريد عدم سداد", "k": 8}

    assert (
        execute(ctx, "search_judgments", arguments).payload
        == execute(ctx, "search_judgments", arguments).payload
    )


# ---- get_judgment ----------------------------------------------------------------------
def test_get_judgment_returns_metadata_and_sections(ctx: ToolContext, session: Session) -> None:
    judgment = a_judgment(session)
    result = execute(ctx, "get_judgment", {"case_number": judgment.case_number})

    assert result.payload["case_number"] == judgment.case_number
    assert result.payload["year_ah"] == judgment.year_ah
    sections = {item["section"] for item in result.payload["sections"]}
    assert sections == {text.section for text in judgment.texts}
    assert all(len(item["text"]) <= 2600 for item in result.payload["sections"])


def test_get_judgment_pages_a_long_section(ctx: ToolContext, session: Session) -> None:
    long_text = max(
        (text for judgment in session.scalars(select(Judgment)).all() for text in judgment.texts),
        key=lambda text: len(text.text),
    )
    if len(long_text.text) <= 2500:
        pytest.skip("no section longer than one page in the fixture judgments")
    number, section = long_text.judgment.case_number, long_text.section

    first = execute(ctx, "get_judgment", {"case_number": number, "section": section})
    offset = first.payload["sections"][0]["next_offset"]
    second = execute(
        ctx, "get_judgment", {"case_number": number, "section": section, "offset": offset}
    )

    assert offset is not None and first.payload["truncated"] is True
    page_two = second.payload["sections"][0]["text"]
    assert normalize(long_text.text[offset : offset + 40]) in normalize(page_two)


def test_get_judgment_errors(ctx: ToolContext, session: Session) -> None:
    judgment = a_judgment(session)
    missing = execute(ctx, "get_judgment", {"case_number": "123456789012"})
    wrong_year = execute(ctx, "get_judgment", {"case_number": judgment.case_number, "year": 1400})

    assert missing.error == "judgment_not_found" and wrong_year.error == "judgment_not_found"


# ---- judgments_citing ------------------------------------------------------------------
def test_judgments_citing_follows_the_citation_graph(ctx: ToolContext, session: Session) -> None:
    edge = session.scalars(
        select(CitationEdge)
        .where(CitationEdge.article_number.is_not(None))
        .order_by(CitationEdge.id)
    ).first()
    if edge is None:
        pytest.skip("the fixture judgments contain no resolved citation")

    result = execute(
        ctx, "judgments_citing", {"law": edge.law_name, "article": edge.article_number}
    )

    assert result.payload["total"] >= 1
    cases = [item["case_number"] for item in result.payload["results"]]
    assert edge.judgment.case_number in cases
    years = [item["year_ah"] for item in result.payload["results"]]
    assert years == sorted(years, reverse=True)  # newest first
    assert all("<source id=" in item["text"] for item in result.payload["results"])


def test_judgments_citing_errors(ctx: ToolContext) -> None:
    none = execute(ctx, "judgments_citing", {"law": COURTS_LAW, "article": 1999})
    unknown = execute(ctx, "judgments_citing", {"law": "قانون غير موجود", "article": 1})

    assert none.error == "no_citing_judgments" and unknown.error == "law_not_found"


# ---- compute_deadline and ask_lawyer ---------------------------------------------------
def test_compute_deadline_through_the_registry(ctx: ToolContext) -> None:
    result = execute(
        ctx,
        "compute_deadline",
        {"event_date": "1444-03-14", "period": 30, "unit": "days", "calendar": "hijri"},
    )

    assert (result.payload["due_date_hijri"], result.payload["due_date_gregorian"]) == (
        "1444-04-15",
        "2022-11-09",
    )
    assert result.sources == {} and not result.pause


def test_ask_lawyer_signals_a_pause(ctx: ToolContext) -> None:
    result = execute(
        ctx, "ask_lawyer", {"question": "هل يوجد شرط تحكيم في العقد؟", "options": ["نعم", "لا"]}
    )

    assert result.pause is True and result.payload["options"] == ["نعم", "لا"]


# ---- stored chunks ---------------------------------------------------------------------
def test_chunk_offsets_point_into_the_section_text(session: Session) -> None:
    chunks = session.scalars(select(JudgmentSection).order_by(JudgmentSection.id).limit(200)).all()
    for chunk in chunks:
        texts = {text.section: text.text for text in chunk.judgment.texts}
        assert texts[chunk.section][chunk.char_start : chunk.char_end] == chunk.text
