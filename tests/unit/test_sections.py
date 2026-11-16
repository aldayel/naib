import pytest

from naib.ingest.sections import detect_sections, heading_key


@pytest.mark.unit
@pytest.mark.parametrize(
    ("line", "key"),
    [
        ("الوقائع", "facts"),
        ("الوقائع:", "facts"),
        ("الأسباب", "reasons"),
        ("منطوق الحكم", "ruling"),
        ("نص الحكم", "ruling"),
        ("النص الكامل", "full_text"),
        ("الوصف", "summary"),
        ("البيانات الوصفية", "metadata"),
        ("سطر عادي", None),
    ],
)
def test_heading_key_recognizes_labels(line: str, key: str | None) -> None:
    assert heading_key(line) == key


@pytest.mark.unit
def test_detect_sections_uses_explicit_body_headings() -> None:
    sections = detect_sections(
        [
            "الوصف",
            "ملخص الدعوى",
            "النص الكامل",
            "الوقائع",
            "وقائع الدعوى",
            "الأسباب",
            "أسباب الحكم",
            "منطوق الحكم",
            "الحكم",
        ]
    )

    assert sections.present == {"facts": True, "reasons": True, "ruling": True}
    assert sections.source == {"facts": "explicit", "reasons": "explicit", "ruling": "explicit"}
    assert sections.labels == {
        "facts": "الوقائع",
        "reasons": "الأسباب",
        "ruling": "منطوق الحكم",
    }


@pytest.mark.unit
def test_detect_sections_prefers_headings_after_full_text() -> None:
    sections = detect_sections(
        [
            "الوقائع",
            "ملخص قديم",
            "النص الكامل",
            "الوقائع",
            "وقائع الدعوى",
            "الأسباب",
            "أسباب الحكم",
            "نص الحكم",
            "الحكم",
        ]
    )

    assert sections.source["facts"] == "explicit"
    assert sections.labels["facts"] == "الوقائع"


@pytest.mark.unit
def test_detect_sections_uses_a_heading_before_full_text_when_body_heading_missing() -> None:
    sections = detect_sections(
        [
            "الوقائع:",
            "الوصف",
            "النص الكامل",
            "وقائع الدعوى",
            "الأسباب",
            "منطوق الحكم",
        ]
    )

    assert sections.source["facts"] == "explicit"
    assert sections.labels["facts"] == "الوقائع"


@pytest.mark.unit
def test_detect_sections_falls_back_to_markers() -> None:
    sections = detect_sections(
        [
            "الوصف",
            "تتلخص وقائع هذه الدعوى في أن المدعي تقدم بصحيفة دعوى.",
            "ولما كانت المدعية قد قدمت بينتها، وحيث إن المدعى عليه لم يحضر.",
            "فأصدرت الدائرة حكمها بإلزام المدعى عليه بالمبلغ، وبالله التوفيق.",
        ]
    )

    assert sections.present == {"facts": True, "reasons": True, "ruling": True}
    assert sections.source == {"facts": "fallback", "reasons": "fallback", "ruling": "fallback"}
    assert sections.labels == {"facts": None, "reasons": None, "ruling": None}


@pytest.mark.unit
def test_detect_sections_marks_absent_sections() -> None:
    sections = detect_sections(["الوصف", "ملخص فقط"])

    assert sections.present == {"facts": False, "reasons": False, "ruling": False}
    assert sections.source == {"facts": "absent", "reasons": "absent", "ruling": "absent"}
