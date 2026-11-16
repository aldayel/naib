"""Detect the summary and the three core sections of a judgment.

Explicit labels are tried first. Many pilot PDFs omit ``الوقائع``, ``الأسباب`` or
``منطوق الحكم``, so a marker-based fallback detects section presence. The fallback
does not claim exact boundaries; it only records that the section is present.
"""

from __future__ import annotations

from dataclasses import dataclass

from naib.text.normalize import normalize

CORE_SECTIONS = ("facts", "reasons", "ruling")

_HEADINGS = {
    "الوصف": "summary",
    "الوقائع": "facts",
    "الاسباب": "reasons",
    "منطوق الحكم": "ruling",
    "نص الحكم": "ruling",
    "النص الكامل": "full_text",
    "البيانات الوصفيه": "metadata",
}

_FALLBACK_MARKERS = {
    "facts": (
        "تتلخص وقائع",
        "تتحصل وقائع",
        "اقامت دعواها",
        "تقدم بصحيفه",
        "تقدمت بصحيفه",
        "اما بعد",
        "الحمدلله",
    ),
    "reasons": (
        "ولما كانت",
        "وبما ان",
        "وحيث",
        "تاسيسا علي",
        "وبعد الاطلاع",
        "من الاسباب",
    ),
    "ruling": (
        "حكمت الدائره",
        "لذلك",
        "فلهذا",
        "وبالله التوفيق",
        "قررت الدائره",
        "وبه تقضي",
        "بالزام",
        "برفض",
        "بتاييد",
        "بثبوت",
        "بعدم اختصاص",
        "بانقضاء",
        "فاصدرت الدائره",
        "حكمها",
        "والله الموفق",
        "لما هو موضح في الاسباب",
    ),
}


@dataclass(frozen=True)
class SectionDetection:
    present: dict[str, bool]
    source: dict[str, str]
    labels: dict[str, str | None]
    starts: dict[str, int | None]


def heading_key(line: str) -> str | None:
    """Return the section key for an exact heading, or ``None``."""
    text = normalize(line).strip(" :\t")
    return _HEADINGS.get(text)


def _first_heading(
    lines: tuple[str, ...] | list[str], key: str, start: int, end: int
) -> int | None:
    for index in range(start, end):
        if heading_key(lines[index]) == key:
            return index
    return None


def _first_marker(lines: tuple[str, ...] | list[str], key: str, start: int) -> int | None:
    markers = tuple(normalize(marker) for marker in _FALLBACK_MARKERS[key])
    for index in range(start, len(lines)):
        text = normalize(lines[index])
        if any(marker in text for marker in markers):
            return index
    return None


def detect_sections(lines: tuple[str, ...] | list[str]) -> SectionDetection:
    """Detect section presence from explicit headings, then from content markers."""
    full_text = _first_heading(lines, "full_text", 0, len(lines))
    body_start = full_text + 1 if full_text is not None else 0

    present: dict[str, bool] = {}
    source: dict[str, str] = {}
    labels: dict[str, str | None] = {}
    starts: dict[str, int | None] = {}

    for key in CORE_SECTIONS:
        heading = _first_heading(lines, key, body_start, len(lines))
        if heading is None and body_start:
            heading = _first_heading(lines, key, 0, body_start)
        if heading is not None:
            present[key] = True
            source[key] = "explicit"
            labels[key] = lines[heading].strip(" :\t")
            starts[key] = heading
            continue
        marker = _first_marker(lines, key, body_start)
        if marker is not None:
            present[key] = True
            source[key] = "fallback"
            labels[key] = None
            starts[key] = marker
        else:
            present[key] = False
            source[key] = "absent"
            labels[key] = None
            starts[key] = None

    return SectionDetection(present=present, source=source, labels=labels, starts=starts)
