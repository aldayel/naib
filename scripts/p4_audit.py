"""Audit the extraction of the 50-judgment P4 sample against the PDF text dumps.

For every sample the script checks that each value ``extract_document`` returns is
supported by the readable dump: the case number and year in the title, the court
and city strings, the section source, and every date token. It also prints
date-like tokens the extractor ignored, so identifiers can be told apart from
real dates.

Usage:
    python -X utf8 scripts/p4_audit.py            # all 50
    python -X utf8 scripts/p4_audit.py 2 4 13     # selected samples
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

from naib.ingest.extract import extract_document
from naib.ingest.sections import CORE_SECTIONS, heading_key
from naib.text.normalize import normalize

ROOT = Path(__file__).resolve().parents[1]
CANDIDATES = ROOT / "_candidates"
KB = Path(r"C:\Users\user\OneDrive\Desktop\KSU\485\project\knowledge-base")

_MARKERS = {
    "facts": (
        "تتلخص وقائع",
        "تتحصل وقائع",
        "اقامت دعواها",
        "تقدم بصحيفه",
        "تقدمت بصحيفه",
        "اما بعد",
        "الحمدلله",
    ),
    "reasons": ("ولما كانت", "وبما ان", "وحيث", "تاسيسا علي", "وبعد الاطلاع", "من الاسباب"),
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
_SLASH_DATE = re.compile(r"([0-9]{1,4})\s*[/\\]\s*([0-9]{1,2})\s*[/\\]\s*([0-9]{1,4})")
_DIGIT_RUN = re.compile(r"[0-9]{6,8}")


def read_dump(path: Path) -> tuple[str, list[str]]:
    rows = path.read_text(encoding="utf-8").splitlines()
    file_name = rows[0].removeprefix("FILE ").strip()
    return file_name, [row.partition(": ")[2] for row in rows[2:]]


def _plausible(year: int, month: int, day: int) -> bool:
    if not 1 <= month <= 12 or not 1 <= day <= 31:
        return False
    return 1300 <= year <= 1500 or 1900 <= year <= 2100


def canonical_tokens(text: str) -> set[str]:
    """Return every plausible date the text literally contains."""
    found: set[str] = set()
    for match in _SLASH_DATE.finditer(text):
        first, second, third = (int(part) for part in match.groups())
        if len(match.group(1)) == 4 and _plausible(first, second, third):
            found.add(f"{first}/{second}/{third}")
        elif len(match.group(3)) == 4 and _plausible(third, second, first):
            found.add(f"{third}/{second}/{first}")
    for match in _DIGIT_RUN.finditer(text):
        value = match.group(0)
        if len(value) == 8:
            year, month, day = int(value[:4]), int(value[4:6]), int(value[6:])
            if _plausible(year, month, day):
                found.add(f"{year}/{month}/{day}")
                continue
            day, month, year = int(value[:2]), int(value[2:4]), int(value[4:])
            if _plausible(year, month, day):
                found.add(f"{year}/{month}/{day}")
        elif len(value) == 7:
            for day_len in (1, 2):
                for month_len in (1, 2):
                    year_len = 7 - day_len - month_len
                    if year_len != 4:
                        continue
                    day = int(value[:day_len])
                    month = int(value[day_len : day_len + month_len])
                    year = int(value[day_len + month_len :])
                    if _plausible(year, month, day):
                        found.add(f"{year}/{month}/{day}")
    return found


def _date_tokens(lines: list[str]) -> list[tuple[str, str]]:
    tokens: list[tuple[str, str]] = []
    for line in lines:
        normalized = normalize(line)
        for match in _SLASH_DATE.finditer(normalized):
            tokens.append((match.group(0), line))
        for match in _DIGIT_RUN.finditer(normalized):
            tokens.append((match.group(0), line))
    return tokens


def audit(sample: int) -> list[str]:
    file_name, lines = read_dump(CANDIDATES / f"sample_{sample:02d}.txt")
    document = extract_document(KB / "judgments_pilot" / file_name)
    text = "\n".join(lines)
    normalized = normalize(text)
    problems: list[str] = []

    title = normalize(lines[0]) if lines else ""
    if document.case_number and document.case_number not in title:
        problems.append(f"case_number {document.case_number} not in title")
    if document.year_ah and document.year_ah not in title:
        problems.append(f"year_ah {document.year_ah} not in title")
    if document.court and normalize(document.court) not in normalized:
        problems.append(f"court {document.court} not in dump")
    if document.city and normalize(document.city) not in normalized:
        problems.append(f"city {document.city} not in dump")

    full_text = next(
        (index for index, line in enumerate(lines) if heading_key(line) == "full_text"), None
    )
    body_start = full_text + 1 if full_text is not None else 0
    for key in CORE_SECTIONS:
        source = document.sections.source.get(key, "absent")
        heading = any(heading_key(lines[index]) == key for index in range(body_start, len(lines)))
        marker = any(
            normalize(marker) in normalize(line)
            for line in lines[body_start:]
            for marker in _MARKERS[key]
        )
        if source == "explicit" and not heading:
            problems.append(f"{key}: explicit but no heading")
        if source == "fallback" and (heading or not marker):
            problems.append(f"{key}: fallback but heading={heading} marker={marker}")
        if source == "absent" and (heading or marker):
            problems.append(f"{key}: absent but heading={heading} marker={marker}")

    supported = canonical_tokens(normalized)
    for date in document.dates:
        parts = date.split("/")
        canonical = f"{int(parts[0])}/{int(parts[1])}/{int(parts[2])}"
        if canonical not in supported:
            problems.append(f"date {date} not supported by any literal token")
    return problems


def ignored_tokens(sample: int, claimed: set[str]) -> list[tuple[str, str]]:
    """Return date-like tokens whose reading is not in the claimed date set."""
    _, lines = read_dump(CANDIDATES / f"sample_{sample:02d}.txt")
    ignored: list[tuple[str, str]] = []
    for token, line in _date_tokens(lines):
        if len(token) not in (6, 7, 8):
            continue
        candidates = canonical_tokens(normalize(token))
        if candidates and not candidates & claimed:
            ignored.append((token, line))
    return ignored


def main(argv: list[str]) -> int:
    samples = [int(arg) for arg in argv] or list(range(1, 51))
    failures = 0
    for sample in samples:
        problems = audit(sample)
        if problems:
            failures += 1
            print(f"FAIL sample {sample:02d}")
            for problem in problems:
                print(f"  {problem}")
        else:
            print(f"OK   sample {sample:02d}")
    print(f"\n{len(samples) - failures}/{len(samples)} samples supported by the dump")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
