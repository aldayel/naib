from naib.eval.extraction import TruthItem, canonical_date, validate_item
from naib.ingest.citations import Citation
from naib.ingest.extract import ExtractedDocument, Header
from naib.ingest.sections import SectionDetection


def _document() -> ExtractedDocument:
    return ExtractedDocument(
        lines=("سطر",),
        header=Header(),
        case_number="2902",
        year_ah="1443",
        court="دائرة الاستئناف الأولى",
        city="جدة",
        sections=SectionDetection(
            present={"facts": True, "reasons": True, "ruling": True},
            source={"facts": "explicit", "reasons": "explicit", "ruling": "explicit"},
            labels={"facts": "الوقائع", "reasons": "الأسباب", "ruling": "منطوق الحكم"},
            starts={"facts": 1, "reasons": 2, "ruling": 3},
        ),
        dates=("1442/10/14",),
        citations=(),
    )


def _truth() -> TruthItem:
    return TruthItem(
        id="P4-001",
        sample=1,
        file="حكم.pdf",
        case_number="2902",
        year_ah="1443",
        court="دائرة الاستئناف الأولى",
        city="جدة",
        sections={"facts": "explicit", "reasons": "explicit", "ruling": "explicit"},
        dates=("1442/10/14",),
        citations=(),
    )


def test_canonical_date_ignores_zero_padding() -> None:
    assert canonical_date("1443/06/01") == "1443/6/1"


def test_validate_item_accepts_matching_document() -> None:
    assert validate_item(_truth(), _document()) == ()


def test_validate_item_reports_field_mismatches() -> None:
    document = ExtractedDocument(
        lines=("سطر",),
        header=Header(),
        case_number="9999",
        year_ah="1444",
        court="المحكمة التجارية",
        city=None,
        sections=SectionDetection(
            present={"facts": True, "reasons": False, "ruling": True},
            source={"facts": "fallback", "reasons": "absent", "ruling": "explicit"},
            labels={"facts": None, "reasons": None, "ruling": "منطوق الحكم"},
            starts={"facts": 1, "reasons": None, "ruling": 3},
        ),
        dates=("1443/06/01",),
        citations=(),
    )

    mismatches = validate_item(_truth(), document)

    assert "case_number: expected 2902, got 9999" in mismatches
    assert "year_ah: expected 1443, got 1444" in mismatches
    assert "court: expected دائرة الاستئناف الأولى, got المحكمة التجارية" in mismatches
    assert "city: expected جدة, got None" in mismatches
    assert "facts section: expected explicit, got fallback" in mismatches
    assert "reasons section: expected explicit, got absent" in mismatches
    assert "dates: expected ('1442/10/14',), got ('1443/6/1',)" in mismatches


def test_validate_item_reports_citation_mismatches() -> None:
    document = ExtractedDocument(
        lines=("سطر",),
        header=Header(),
        case_number="2902",
        year_ah="1443",
        court="دائرة الاستئناف الأولى",
        city="جدة",
        sections=SectionDetection(
            present={"facts": True, "reasons": True, "ruling": True},
            source={"facts": "explicit", "reasons": "explicit", "ruling": "explicit"},
            labels={"facts": "الوقائع", "reasons": "الأسباب", "ruling": "منطوق الحكم"},
            starts={"facts": 1, "reasons": 2, "ruling": 3},
        ),
        dates=("1442/10/14",),
        citations=(Citation(article="30", law="نظام المحاكم التجارية"),),
    )

    mismatches = validate_item(_truth(), document)

    assert (
        "citations: expected (), got (Citation(article='30', "
        "law='نظام المحاكم التجارية'),)" in mismatches
    )
