from pathlib import Path

import pytest

from naib.text.normalize import normalize

FIXTURE = Path(__file__).parents[1] / "fixtures" / "judgment_439493147_page1_excerpt.txt"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # NFKC: Arabic presentation forms become base letters (the word ﺍﻟﺴﻨﺔ from the fixture).
        ("".join(chr(code) for code in (0xFE8D, 0xFEDF, 0xFEB4, 0xFEE8, 0xFE94)), "السنه"),
        # Tatweel is removed.
        ("محكـمة", "محكمه"),
        ("ه" + chr(0x0640), "ه"),
        # Diacritics are removed.
        ("حُكْمٌ", "حكم"),
        ("مُدَّعِي", "مدعي"),
        # Superscript alef (U+0670) is a diacritic too.
        ("هٰذا", "هذا"),
        # Alef forms fold to bare alef.
        ("أحمد", "احمد"),
        ("إبراهيم", "ابراهيم"),
        ("آمن", "امن"),
        ("ٱلله", "الله"),
        # Alef maqsura folds to yeh.
        ("مصطفى", "مصطفي"),
        ("الدعوى", "الدعوي"),
        # Teh marbuta folds to heh.
        ("شركة", "شركه"),
        ("المحكمة", "المحكمه"),
        # Arabic-Indic digits become ASCII.
        ("١٤٤٣", "1443"),
        # Eastern Arabic-Indic (Persian) digits become ASCII.
        ("۱۴۴۳", "1443"),
        # Mixed digit scripts in one string.
        ("عام ١٤٤٣ و 1443 و ۱۴۴۳", "عام 1443 و 1443 و 1443"),
        # Whitespace collapses and is trimmed.
        ("  الوقائع \n\n  والأسباب  ", "الوقائع والاسباب"),
        # Tabs and non-breaking spaces count as whitespace.
        ("الوقائع\tوالأسباب\u00a0", "الوقائع والاسباب"),
        # Empty input stays empty.
        ("", ""),
        # Already-normalized text is unchanged.
        ("المحكمه التجاريه", "المحكمه التجاريه"),
        # Punctuation and Latin text are preserved.
        ("المادة (12) من نظام الشركات", "الماده (12) من نظام الشركات"),
    ],
)
def test_normalize_folds_each_rule(raw: str, expected: str) -> None:
    assert normalize(raw) == expected


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw",
    [
        "أحمد",
        "١٤٤٣",
        "  الوقائع  ",
        "\ufedf\ufecc\ufe8e\ufee1",
        "حُكْمٌ",
    ],
)
def test_normalize_is_idempotent(raw: str) -> None:
    once = normalize(raw)
    assert normalize(once) == once


@pytest.mark.unit
def test_real_judgment_extract_has_presentation_forms() -> None:
    raw = FIXTURE.read_text(encoding="utf-8")
    assert any(0xFB50 <= ord(char) <= 0xFEFF for char in raw)


@pytest.mark.unit
def test_normalized_real_judgment_has_no_presentation_forms_or_diacritics() -> None:
    normalized = normalize(FIXTURE.read_text(encoding="utf-8"))
    assert not any(0xFB50 <= ord(char) <= 0xFEFF for char in normalized)
    assert not any(0x064B <= ord(char) <= 0x0652 or ord(char) == 0x0670 for char in normalized)
    assert "\u0640" not in normalized


@pytest.mark.unit
def test_normalized_real_judgment_header_is_readable() -> None:
    normalized = normalize(FIXTURE.read_text(encoding="utf-8"))
    assert "المعرف: uvxBNR7FBSZ2KDkTwzbZ" in normalized
    assert "السنه: 1443" in normalized
    assert "حكمت الدائره: برفض الدعوي" in normalized
