import pytest

from naib.ingest.ordinals import format_article_number, parse_article_number


@pytest.mark.unit
@pytest.mark.parametrize("number", range(1, 301))
def test_round_trip_one_to_three_hundred(number: int) -> None:
    assert parse_article_number(format_article_number(number)) == number


@pytest.mark.unit
@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("المادة الأولى", 1),
        ("المادة الثانية عشرة", 12),
        ("المادة الحادية عشرة", 11),
        ("المادة الحادية والعشرون", 21),
        ("المادة الخامسة والعشرون", 25),
        ("المادة المائة", 100),
        ("المادة المائة والأولى", 101),
        ("المادة المائتان", 200),
        ("المادة الثالثة والأربعون بعد المائتين", 243),
        ("المادة (67)", 67),
        ("المادة ٢٥", 25),
        ("المادة ۱۴۴", 144),
    ],
)
def test_real_headings(label: str, expected: int) -> None:
    assert parse_article_number(label) == expected


@pytest.mark.unit
def test_missing_and_unparseable_labels_return_none() -> None:
    assert parse_article_number(None) is None
    assert parse_article_number("") is None
    assert parse_article_number("المادة") is None
    assert parse_article_number("تفاصيل النظام") is None


@pytest.mark.unit
def test_format_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        format_article_number(0)
    with pytest.raises(ValueError):
        format_article_number(301)
