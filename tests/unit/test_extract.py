import pytest

from naib.ingest.extract import (
    extract_case_number,
    extract_city,
    extract_court,
    extract_dates,
    extract_year_ah,
    fix_visual_ltr,
    parse_header,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    ("visual", "logical"),
    [
        ("31/2/2441هـ", "1442/2/13هـ"),
        ("03/9/0202م", "2020/9/30م"),
        ("540.9", "9.045"),
        ("3441هـ", "1443هـ"),
    ],
)
def test_fix_visual_ltr_repairs_reversed_ltr_runs(visual: str, logical: str) -> None:
    assert fix_visual_ltr(visual) == logical


@pytest.mark.unit
def test_parse_header_reads_value_before_label() -> None:
    header = parse_header(
        [
            "حكم المحكمة التجارية في القضية رقم 2902 لعام1443 هـ",
            "1Sht84vmWPB9VS5المعرف:",
            "judicialالتصنيف:",
            "القانون التجاري",
            "المجال القانوني:",
            "الأحكام القضائية التجارية",
            "المجال الفرعي:",
            "وزارة العدل",
            "الجهة المصدرة:",
            "2021السنة:",
            "الوصف",
        ]
    )

    assert header.identifier == "1Sht84vmWPB9VS5"
    assert header.classification == "judicial"
    assert header.legal_field == "القانون التجاري"
    assert header.sub_field == "الأحكام القضائية التجارية"
    assert header.authority == "وزارة العدل"
    assert header.year == "2021"


@pytest.mark.unit
def test_parse_header_reads_metadata_style_labels() -> None:
    header = parse_header(
        [
            "البيانات الوصفية",
            "257المعرف",
            "وزارة العدل",
            "الجهة",
            "التصنيف",
            "1443هـ",
            "تاريخ النفاذ",
            "4عدد المواد",
            "الوصف",
        ]
    )

    assert header.identifier == "257"
    assert header.authority == "وزارة العدل"
    assert header.classification is None
    assert header.year == "1443"


@pytest.mark.unit
def test_extract_case_number_and_year_from_title() -> None:
    lines = ["حكم المحكمة التجارية في القضية رقم 439173498 لعام1443 هـ"]

    assert extract_case_number(lines) == "439173498"
    assert extract_year_ah(lines) == "1443"


@pytest.mark.unit
def test_extract_court_prefers_named_chamber() -> None:
    assert (
        extract_court(["فلدى الدائرة التجارية السابعة وبناء على القضية"])
        == "الدائرة التجارية السابعة"
    )
    assert (
        extract_court(["فلدى دائرة الاستئناف الأولى وبناء على القضية"]) == "دائرة الاستئناف الأولى"
    )
    assert extract_court(["المحكمة التجارية بجدة"]) == "المحكمة التجارية"


@pytest.mark.unit
def test_extract_court_keeps_multiword_chamber_ordinals() -> None:
    assert (
        extract_court(["فلدى الدائرة التجارية الحادية عشر وبناء على القضية"])
        == "الدائرة التجارية الحادية عشر"
    )
    assert (
        extract_court(["فلدى الدائرة التجارية السابعة عشر وبناء على القضية"])
        == "الدائرة التجارية السابعة عشر"
    )


@pytest.mark.unit
def test_extract_court_ignores_incidental_court_references() -> None:
    assert (
        extract_court(
            [
                "حكم المحكمة التجارية في القضية رقم 449018353 لعام1444 هـ",
                "إلا أن دائرة الاستئناف",
                "المستعجل..",
                "قيد النظر لدى الدائرة التجارية الخامسة عشرة بالمحكمة التجارية بجدة",
            ]
        )
        == "المحكمة التجارية"
    )


@pytest.mark.unit
def test_extract_court_accepts_a_judgment_heading() -> None:
    assert (
        extract_court(["حكم دائرة الاستئناف الثالثة", "وبناء على القضية رقم 4470416409"])
        == "دائرة الاستئناف الثالثة"
    )


@pytest.mark.unit
@pytest.mark.parametrize(
    ("line", "city"),
    [
        ("المحكمة التجارية بجدة", "جدة"),
        ("المحكمة التجارية بالرياض", "الرياض"),
        ("المحكمة التجارية بالدمام", "الدمام"),
        ("المحكمة التجارية بالمدينة المنورة", "المدينة المنورة"),
        ("المحكمة التجارية بمحافظة جدة", "جدة"),
    ],
)
def test_extract_city(line: str, city: str) -> None:
    assert extract_city([line]) == city


@pytest.mark.unit
def test_extract_dates_normalizes_spaced_and_compact_forms() -> None:
    dates = extract_dates(
        [
            "وتاريخ ابتداء التعامل1442 /2 /13 هـ الموافق2020 /9 /30 م",
            "جلسة مرئية في14440707 هـ",
            "عقد بتاريخ20150607 م",
        ]
    )

    assert "1442/2/13" in dates
    assert "2020/9/30" in dates
    assert "1444/07/07" in dates
    assert "2015/06/07" in dates


@pytest.mark.unit
def test_extract_dates_parses_compact_day_month_year() -> None:
    dates = extract_dates(
        [
            "وتاريخ الوكالة 01061443 هـ",
            "جلسة هذا اليوم 27081444 هـ",
        ]
    )

    assert dates == ("1443/06/01", "1444/08/27")


@pytest.mark.unit
def test_extract_dates_skips_invalid_compact_numbers() -> None:
    dates = extract_dates(
        [
            "وكالة رقم 44497523 وتاريخ 1444/01/25 هـ",
            "فاتورة برقم (MK20000413) :وتاريخ 2020/2/27 :م",
            "بتاريخ 20201330 م",
        ]
    )

    assert dates == ("1444/01/25", "2020/2/27")


@pytest.mark.unit
def test_extract_dates_parses_seven_digit_compact_dates() -> None:
    dates = extract_dates(
        [
            "جلسة يوم ٢٤١١٤٤٤ حضر طرفا الدعوى",
            "وفي جلسة يوم ١١٢١٤٤٤ تشير الدائرة",
            "وتاريخ ١٨٥١٤٤٣ هـ",
            "وتاريخ ١٦٢٢٠١٣ م",
        ]
    )

    assert dates == ("1444/01/24", "1444/02/11", "1443/05/18", "2013/02/16")


@pytest.mark.unit
def test_extract_dates_skips_six_digit_and_implausible_runs() -> None:
    dates = extract_dates(["رقم 1234567", "رقم 9999999", "بتاريخ 2020133 م", "عن شهر ١٢٢٠١٣ م"])

    assert dates == ()
