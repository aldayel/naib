# Fixture provenance: tests/fixtures/boe_sample.html is cut, without editing the Arabic text,
# from https://laws.boe.gov.sa/BoeLaws/Laws/LawDetails/38334008-3b70-4c6c-b3af-aba3016a8061/1
# (نظام المحاكم التجارية, fetched 2026-11-16).  It keeps the page's own markup for the title
# lines, the first chapter heading and articles 3, 16 (amended) and 39 (cancelled).  The only
# line that is not from the site is the final "<p>outside the law text</p>" boundary marker.
import json
import ssl
import urllib.error
from pathlib import Path

import pytest

from naib.ingest.boe import (
    LawSource,
    PoliteFetcher,
    build_chunks,
    ca_issuers_url,
    clean_text,
    document_id_for,
    is_tls_verification_error,
    parse_law_page,
)
from naib.ingest.ordinals import parse_article_number

FIXTURE = Path(__file__).parents[1] / "fixtures" / "boe_sample.html"
SOURCE = LawSource(
    law_name="نظام المحاكم التجارية",
    url="https://laws.boe.gov.sa/BoeLaws/Laws/LawDetails/38334008-3b70-4c6c-b3af-aba3016a8061/1",
    tier="procedure",
    filename="boe_sample.html",
)


@pytest.fixture(scope="module")
def html() -> str:
    return FIXTURE.read_text(encoding="utf-8")


@pytest.mark.unit
def test_finds_every_article_in_order(html: str) -> None:
    law = parse_law_page(html)
    assert [a.heading for a in law.articles] == [
        "المادة الثالثة",
        "المادة السادسة عشرة",
        "المادة التاسعة والثلاثون",
    ]
    assert [a.number for a in law.articles] == ["الثالثة", "السادسة عشرة", "التاسعة والثلاثون"]
    assert [parse_article_number(a.heading) for a in law.articles] == [3, 16, 39]


@pytest.mark.unit
def test_preamble_stops_at_the_law_title(html: str) -> None:
    law = parse_law_page(html)
    assert law.preamble.split("\n") == [
        "نظام المحاكم التجارية",
        "1441 هـ",
        "بسم الله الرحمن الرحيم",
        "مرسوم ملكي رقم (م/93) وتاريخ 1441/8/15هـ",
    ]


@pytest.mark.unit
def test_chapter_heading_and_outside_text_are_not_article_text(html: str) -> None:
    law = parse_law_page(html)
    everything = law.preamble + "".join(a.text for a in law.articles)
    assert "الباب الأول" not in everything
    assert "outside the law text" not in everything


@pytest.mark.unit
def test_ordered_list_items_are_numbered(html: str) -> None:
    lines = parse_law_page(html).articles[0].text.split("\n")
    assert lines[0] == "المادة الثالثة"
    assert lines[1] == "يتولى المجلس الأعلى للقضاء -وفقًا لاختصاصاته- النظر في الآتي:"
    assert lines[2].startswith("1- إنشاء المحاكم التجارية في المناطق والمحافظات بحسب الحاجة")
    assert lines[3].startswith("2- تأليف دوائر استئناف ودوائر ابتدائية")
    assert len(lines) == 4


@pytest.mark.unit
def test_article_text_is_verbatim_from_the_html(html: str) -> None:
    law = parse_law_page(html)
    for article in law.articles:
        for line in article.body.split("\n"):
            content = line.split("- ", 1)[1] if line[0].isdigit() else line
            assert content in html.replace("&nbsp;", " ")


@pytest.mark.unit
def test_amended_article_keeps_body_and_amendment_note(html: str) -> None:
    article = parse_law_page(html).articles[1]
    assert article.body.startswith(
        "تختص المحكمة بالنظر في الآتي:\n1- المنازعات التي تنشأ بين التجار"
    )
    assert "3- منازعات الشركاء في شركة المضاربة." in article.body
    assert article.amendments_label == "تعديلات المادة"
    assert article.amendments.startswith("- عُدلت الفقرة (3) من هذه المادة")
    assert article.amendments.endswith('في نظام المعاملات المدنية".')
    # The heading is not repeated by the popup copy, and the note comes after the body.
    assert article.text.count("المادة السادسة عشرة") == 1
    assert article.text.index("تعديلات المادة") > article.text.index("9- دعاوى التعويض")
    assert not article.canceled


@pytest.mark.unit
def test_cancelled_article_is_flagged(html: str) -> None:
    articles = parse_law_page(html).articles
    assert [a.canceled for a in articles] == [False, False, True]
    assert articles[2].amendments == ""
    assert articles[2].text == (
        "المادة التاسعة والثلاثون\n"
        "للمحكمة أن تعدِل بقرار تثبته في محضر الجلسة عما أمرت به من إجراءات الإثبات، "
        "أو ألا تأخذ بنتيجة إجراء الإثبات، بشرط أن تبين أسباب ذلك العدول."
    )


@pytest.mark.unit
def test_build_chunks_matches_the_knowledge_base_schema(html: str) -> None:
    chunks = build_chunks(SOURCE, parse_law_page(html), "2026-11-16T00:00:00+00:00")
    document_id = document_id_for(SOURCE.url)
    assert list(chunks[0]) == [
        "chunk_id",
        "document_id",
        "law_name",
        "article_number",
        "chunk_index",
        "tier",
        "status",
        "source_type",
        "source_url",
        "indexed_at",
        "text",
    ]
    assert [c["chunk_index"] for c in chunks] == [0, 1, 2, 3]
    assert [c["chunk_id"] for c in chunks] == [f"{document_id}:{i}" for i in range(4)]
    assert [c["article_number"] for c in chunks] == [
        None,
        "الثالثة",
        "السادسة عشرة",
        "التاسعة والثلاثون",
    ]
    assert [c["status"] for c in chunks] == ["in_force", "in_force", "in_force", "superseded"]
    assert {c["tier"] for c in chunks} == {"procedure"}
    assert {c["source_type"] for c in chunks} == {"saudi_law"}
    assert str(chunks[1]["text"]).startswith("المادة الثالثة\n")
    json.dumps(chunks, ensure_ascii=False)


@pytest.mark.unit
def test_document_id_is_stable_uuid5_of_the_url() -> None:
    assert document_id_for(SOURCE.url) == document_id_for(SOURCE.url)
    assert document_id_for(SOURCE.url) != document_id_for(SOURCE.url + "x")
    assert len(document_id_for(SOURCE.url)) == 36


@pytest.mark.unit
def test_clean_text_only_touches_whitespace() -> None:
    assert clean_text("  أ   ب\t\n\n \n ج ") == "أ ب\nج"


@pytest.mark.unit
def test_fetcher_waits_between_requests_to_the_same_host() -> None:
    now = [100.0]
    slept: list[float] = []

    def sleep(seconds: float) -> None:
        slept.append(seconds)
        now[0] += seconds

    fetcher = PoliteFetcher(min_delay=10.0, sleep=sleep, clock=lambda: now[0])
    fetcher.wait_turn("laws.boe.gov.sa")
    now[0] += 4.0
    fetcher.wait_turn("laws.boe.gov.sa")
    fetcher.wait_turn("other.example")
    assert slept == [6.0]
    assert fetcher.request_count == 3


@pytest.mark.unit
def test_fetcher_obeys_robots_rules() -> None:
    fetcher = PoliteFetcher()
    fetcher.set_robots("laws.boe.gov.sa", "User-agent: *\nCrawl-delay: 10\nDisallow: /search/\n")
    assert fetcher.allowed("https://laws.boe.gov.sa/BoeLaws/Laws/LawDetails/abc/1")
    assert not fetcher.allowed("https://laws.boe.gov.sa/search/anything")


@pytest.mark.unit
def test_ca_issuers_url_is_read_from_der_bytes() -> None:
    url = b"http://ca.example/intermediate.crt"
    der = b"\x30\x10" + b"\x06\x08\x2b\x06\x01\x05\x05\x07\x30\x02\x86" + bytes([len(url)]) + url
    assert ca_issuers_url(der + b"\x00\x01") == url.decode()
    assert ca_issuers_url(b"\x30\x03\x02\x01\x01") is None


@pytest.mark.unit
def test_tls_verification_errors_are_recognised_through_urlerror() -> None:
    wrapped = urllib.error.URLError(ssl.SSLCertVerificationError("verify failed"))
    assert is_tls_verification_error(wrapped)
    assert not is_tls_verification_error(urllib.error.URLError("timed out"))
