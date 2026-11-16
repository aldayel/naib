"""Extract Arabic judgment text from PDFs.

Plain PDF text extraction returns the visual order of an RTL page: digit runs are
reversed, numbers move to the wrong end of a line, and multi-column pages are read
in content-stream order. The primary extractor rebuilds each line from character
boxes, sorts blocks by page position, then repairs the visual LTR runs.
"""

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf

from naib.ingest.citations import Citation, extract_citations
from naib.ingest.sections import SectionDetection, detect_sections
from naib.text.normalize import normalize

_LTR_BIDI = {"L", "EN", "AN"}
_NEUTRAL_BIDI = {"WS", "ON", "BN", "CS", "ET", "ES", "B", "S"}
_TRAILING_PUNCTUATION = ".،؛:!?"

_HEADER_LABELS: tuple[tuple[str, str], ...] = tuple(
    sorted(
        (
            ("المعرف", "identifier"),
            ("التصنيف", "classification"),
            ("المجال القانوني", "legal_field"),
            ("المجال الفرعي", "sub_field"),
            ("الجهة المصدرة", "authority"),
            ("الجهة", "authority"),
            ("السنة", "year"),
            ("تاريخ النفاذ", "year"),
        ),
        key=lambda item: len(item[0]),
        reverse=True,
    )
)

_DATE_PATTERNS = (
    re.compile(r"([0-9]{4})\s*[/\\]\s*([0-9]{1,2})\s*[/\\]\s*([0-9]{1,2})"),
    re.compile(r"([0-9]{1,2})\s*[/\\]\s*([0-9]{1,2})\s*[/\\]\s*([0-9]{4})"),
    re.compile(r"(?<![0-9A-Za-z])([0-9]{8})(?![0-9A-Za-z])"),
    re.compile(r"(?<![0-9A-Za-z])([0-9]{7})(?![0-9A-Za-z])"),
)

_CHAMBER_ORDINAL = (
    r"(?:"
    r"الحادية عشرة|الحادية عشر|الثانية عشرة|الثانية عشر|الثالثة عشرة|الثالثة عشر|"
    r"الرابعة عشرة|الرابعة عشر|الخامسة عشرة|الخامسة عشر|السادسة عشرة|السادسة عشر|"
    r"السابعة عشرة|السابعة عشر|الثامنة عشرة|الثامنة عشر|التاسعة عشرة|التاسعة عشر|"
    r"الحادية والعشرون|الثانية والعشرون|الثالثة والعشرون|الرابعة والعشرون|"
    r"الخامسة والعشرون|السادسة والعشرون|السابعة والعشرون|الثامنة والعشرون|"
    r"التاسعة والعشرون|الثلاثون|"
    r"الأولى|الاولى|الثانية|الثالثة|الرابعة|الخامسة|السادسة|السابعة|الثامنة|"
    r"التاسعة|العاشرة|العشرون"
    r")"
)

_COURT_PATTERNS = (
    re.compile(rf"(?:فلدى|حكم)\s+(دائرة\s+الاستئناف\s+{_CHAMBER_ORDINAL})"),
    re.compile(rf"(?:فلدى|حكم)\s+(الدائرة\s+التجارية\s+{_CHAMBER_ORDINAL})"),
    re.compile(rf"(?:فلدى|حكم)\s+(الدائرة\s+{_CHAMBER_ORDINAL})"),
    re.compile(r"(المحكمة\s+التجارية)"),
)

_CITY_PATTERNS = (
    re.compile(r"بالمدينة\s+المنورة"),
    re.compile(r"بمحافظة\s+([^\s\.،]+)"),
    re.compile(r"بمدينة\s+([^\s\.،]+)"),
    re.compile(r"ب(جدة|الرياض|الدمام|مكة|المدينة|الطائف|بريدة|تبوك|أبها|حائل|نجران|جيزان)"),
)


@dataclass(frozen=True)
class Header:
    identifier: str | None = None
    classification: str | None = None
    legal_field: str | None = None
    sub_field: str | None = None
    authority: str | None = None
    year: str | None = None


@dataclass(frozen=True)
class ExtractedDocument:
    lines: tuple[str, ...]
    header: Header
    case_number: str | None
    year_ah: str | None
    court: str | None
    city: str | None
    sections: SectionDetection
    dates: tuple[str, ...]
    citations: tuple[Citation, ...]


def _is_ltr(char: str) -> bool:
    return unicodedata.bidirectional(char) in _LTR_BIDI or char.isdigit()


def _is_neutral(char: str) -> bool:
    return unicodedata.bidirectional(char) in _NEUTRAL_BIDI


def fix_visual_ltr(text: str) -> str:
    """Reverse LTR runs that were laid out visually inside an RTL line."""
    chars = list(text)
    out: list[str] = []
    i = 0
    while i < len(chars):
        if _is_ltr(chars[i]):
            start = i
            i += 1
            while i < len(chars) and (_is_ltr(chars[i]) or _is_neutral(chars[i])):
                i += 1
            end = i
            while end > start and chars[end - 1] in _TRAILING_PUNCTUATION:
                end -= 1
            out.extend(reversed(chars[start:end]))
            out.extend(chars[end:i])
        elif _is_neutral(chars[i]):
            start = i
            while i < len(chars) and _is_neutral(chars[i]):
                i += 1
            if i < len(chars) and _is_ltr(chars[i]):
                end = i
                while end < len(chars) and (_is_ltr(chars[end]) or _is_neutral(chars[end])):
                    end += 1
                trail = end
                while trail > start and chars[trail - 1] in _TRAILING_PUNCTUATION:
                    trail -= 1
                out.extend(reversed(chars[start:trail]))
                out.extend(chars[trail:end])
                i = end
            else:
                out.extend(chars[start:i])
        else:
            out.append(chars[i])
            i += 1
    return "".join(out)


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


def _line_text(line: dict[str, Any]) -> str:
    spans = line.get("spans", [])
    chars: list[dict[str, Any]] = []
    if isinstance(spans, list):
        for span in spans:
            if not isinstance(span, dict):
                continue
            span_chars = span.get("chars", [])
            if isinstance(span_chars, list):
                chars.extend(char for char in span_chars if isinstance(char, dict))
    chars.sort(key=lambda char: (char["bbox"][0], char["bbox"][2]), reverse=True)
    raw = "".join(str(char["c"]) for char in chars).replace("\x00", "")
    return _clean(fix_visual_ltr(raw))


def _open_document(path: Path) -> Any:
    return pymupdf.open(path)  # type: ignore[no-untyped-call]


def extract_lines(path: Path) -> tuple[str, ...]:
    """Extract logical reading-order lines from a judgment PDF."""
    document = _open_document(path)
    lines: list[str] = []
    for page in document:
        blocks = [block for block in page.get_text("rawdict")["blocks"] if block.get("lines")]
        blocks.sort(key=lambda block: (round(block["bbox"][1], 1), -round(block["bbox"][2], 1)))
        for block in blocks:
            block_lines = block["lines"]
            block_lines.sort(
                key=lambda line: (round(line["bbox"][1], 1), -round(line["bbox"][2], 1))
            )
            for line in block_lines:
                text = _line_text(line)
                if text:
                    lines.append(text)
    return tuple(lines)


def extract_plain_lines(path: Path) -> tuple[str, ...]:
    """Extract the baseline ``page.get_text()`` lines without RTL repair."""
    document = _open_document(path)
    lines: list[str] = []
    for page in document:
        for line in page.get_text("text").splitlines():
            text = _clean(line)
            if text:
                lines.append(text)
    return tuple(lines)


def _label_key(line: str) -> str | None:
    text = _clean(line)
    for label, key in _HEADER_LABELS:
        if label in text:
            return key
    return None


def _strip_label(line: str, label: str) -> str:
    return _clean(line.replace(label, "", 1)).strip(" :\t")


def parse_header(lines: tuple[str, ...] | list[str]) -> Header:
    """Read the header fields from the first page.

    Some layouts put the value before the label (``257المعرف``), some put the label
    before the value (``المعرف: 257``), and some put the value on the previous line
    (``وزارة العدل`` then ``الجهة``). Values are preserved as printed.
    """
    values: dict[str, str] = {}
    consumed: set[int] = set()
    cleaned = [_clean(line) for line in lines]

    for index, text in enumerate(cleaned):
        for label, key in _HEADER_LABELS:
            if label not in text:
                continue
            value = _strip_label(text, label)
            if not value and index > 0 and index - 1 not in consumed:
                previous = cleaned[index - 1]
                if _label_key(previous) is None:
                    value = previous
                    consumed.add(index - 1)
            if value and key == "year":
                year_match = re.search(r"[0-9]{4}", value)
                if year_match:
                    value = year_match.group(0)
            if value and key not in values:
                values[key] = value
            break

    return Header(
        identifier=values.get("identifier"),
        classification=values.get("classification"),
        legal_field=values.get("legal_field"),
        sub_field=values.get("sub_field"),
        authority=values.get("authority"),
        year=values.get("year"),
    )


def extract_case_number(lines: tuple[str, ...] | list[str]) -> str | None:
    match = re.search(r"القضيه رقم\s*([0-9]+)", normalize("\n".join(lines)))
    return match.group(1) if match else None


def extract_year_ah(lines: tuple[str, ...] | list[str]) -> str | None:
    text = normalize("\n".join(lines))
    match = re.search(r"لعام\s*([0-9]{4})", text)
    if match:
        return match.group(1)
    header = parse_header(lines)
    if header.year and header.year.isdigit() and 1300 <= int(header.year) <= 1500:
        return header.year
    return None


def extract_court(lines: tuple[str, ...] | list[str]) -> str | None:
    text = "\n".join(lines)
    for pattern in _COURT_PATTERNS:
        match = pattern.search(text)
        if match:
            return match.group(1) if match.lastindex else match.group(0)
    return None


def extract_city(lines: tuple[str, ...] | list[str]) -> str | None:
    text = "\n".join(lines)
    for pattern in _CITY_PATTERNS:
        match = pattern.search(text)
        if match:
            if match.lastindex:
                return match.group(1)
            return match.group(0).removeprefix("ب")
    return None


def _is_plausible_date(year: int, month: int, day: int) -> bool:
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return False
    return 1300 <= year <= 1500 or 1900 <= year <= 2100


def _compact_date(value: str) -> str | None:
    if len(value) == 8:
        year, month, day = int(value[:4]), int(value[4:6]), int(value[6:])
        if _is_plausible_date(year, month, day):
            return f"{year}/{month:02d}/{day:02d}"
        day, month, year = int(value[:2]), int(value[2:4]), int(value[4:])
        if _is_plausible_date(year, month, day):
            return f"{year}/{month:02d}/{day:02d}"
        return None
    if len(value) == 7:
        year = int(value[-4:])
        prefix = value[:-4]
        for day_length in (2, 1):
            if len(prefix) - day_length < 1:
                continue
            day = int(prefix[:day_length])
            month = int(prefix[day_length:])
            if _is_plausible_date(year, month, day):
                return f"{year}/{month:02d}/{day:02d}"
    return None


def extract_dates(lines: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    text = normalize("\n".join(lines))
    dates: list[str] = []
    for pattern in _DATE_PATTERNS:
        for match in pattern.finditer(text):
            groups = match.groups()
            if len(groups) == 1:
                value = _compact_date(groups[0])
                if value is None:
                    continue
            elif len(groups[0]) == 4:
                value = f"{groups[0]}/{groups[1]}/{groups[2]}"
            else:
                value = f"{groups[2]}/{groups[1]}/{groups[0]}"
            if value not in dates:
                dates.append(value)
    return tuple(dates)


def extract_document(path: Path) -> ExtractedDocument:
    lines = extract_lines(path)
    return ExtractedDocument(
        lines=lines,
        header=parse_header(lines),
        case_number=extract_case_number(lines),
        year_ah=extract_year_ah(lines),
        court=extract_court(lines),
        city=extract_city(lines),
        sections=detect_sections(lines),
        dates=extract_dates(lines),
        citations=tuple(extract_citations("\n".join(lines))),
    )
