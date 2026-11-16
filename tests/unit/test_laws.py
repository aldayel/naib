from pathlib import Path

import pytest

from naib.ingest.laws import (
    AliasTable,
    article_heading,
    article_number_from_text,
    build_record,
    content_sha256,
    load_alias_table,
)

ALIASES = Path(__file__).parents[2] / "data" / "law_aliases.yaml"


@pytest.fixture
def aliases() -> AliasTable:
    return load_alias_table(
        ALIASES,
        ["نظام الشركات", "نظام المرافعات الشرعية ولائحته التنفيذية"],
    )


@pytest.mark.unit
def test_alias_resolution(aliases: AliasTable) -> None:
    assert aliases.resolve("نظام المرافعات") == "نظام المرافعات الشرعية ولائحته التنفيذية"
    assert aliases.resolve("نظام المرافعات الشرعية") == ("نظام المرافعات الشرعية ولائحته التنفيذية")
    assert aliases.resolve("نظام الشركات") == "نظام الشركات"


@pytest.mark.unit
def test_unknown_alias_returns_none(aliases: AliasTable) -> None:
    assert aliases.resolve("نظام غير موجود") is None


@pytest.mark.unit
def test_aliases_for_includes_canonical_and_forms(aliases: AliasTable) -> None:
    forms = aliases.aliases_for("نظام المرافعات الشرعية ولائحته التنفيذية")
    assert "نظام المرافعات" in forms
    assert "نظام المرافعات الشرعية" in forms


@pytest.mark.unit
def test_article_heading_and_number() -> None:
    text = "المادة الثالثة عشرة\nتسري أحكام هذا النظام."
    assert article_heading(text) == "المادة الثالثة عشرة"
    assert article_number_from_text(text) == 13


@pytest.mark.unit
def test_full_heading_beats_truncated_fallback() -> None:
    text = "المادة الحادية عشرة\nيعمل بهذا النظام."
    assert article_number_from_text(text, "الحادية") == 11


@pytest.mark.unit
def test_build_record_normalizes_and_resolves(aliases: AliasTable) -> None:
    raw = {
        "chunk_id": "abc:0",
        "law_name": "نظام المرافعات",
        "article_number": "الحادية",
        "tier": "procedure",
        "status": "in_force",
        "source_url": "https://example.test",
        "text": "المادة الحادية عشرة\nتسري أحكام هذا النظام.",
    }
    record = build_record(raw, aliases)

    assert record.law_name == "نظام المرافعات الشرعية ولائحته التنفيذية"
    assert record.article_number == 11
    assert record.article_label == "المادة الحادية عشرة"
    assert "أحكام" not in record.text_norm
    assert record.text_norm.startswith("الماده الحاديه عشره")
    assert record.content_sha256 == content_sha256(record.text_norm)


@pytest.mark.unit
def test_content_hash_is_stable() -> None:
    assert content_sha256("نص") == content_sha256("نص")
    assert content_sha256("نص") != content_sha256("نص آخر")
