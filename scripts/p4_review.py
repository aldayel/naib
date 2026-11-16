"""Print a compact review sheet for the 50-judgment P4 sample.

The sheet shows what the readable PDF dump says (title, header year, court and
city mentions, section headings, raw date tokens) next to what ``extract_document``
claims. It exists to rebuild the extraction truth set by reading the source text,
never by copying the extractor's own output.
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

_COURT_HINT = re.compile(r"دائرة|المحكمة التجارية")
_CITY_HINT = re.compile(
    r"بجدة|بالرياض|بالدمام|بمكة|بالمدينة|بالطائف|ببريدة|بتبوك|بأبها|بحائل|بنجران|بجيزان"
    r"|بمحافظة|بمدينة"
)
_DATE_HINT = re.compile(r"[0-9]{1,4}\s*[/\\]\s*[0-9]{1,2}\s*[/\\]\s*[0-9]{1,4}|[0-9]{7,8}")
_FALLBACK_HINT = re.compile(
    r"تتلخص وقائع|تتحصل وقائع|اقامت دعواها|تقدم بصحيفه|تقدمت بصحيفه|اما بعد|الحمدلله"
    r"|ولما كانت|وبما ان|وحيث|تاسيسا علي|وبعد الاطلاع|من الاسباب"
    r"|حكمت الدائره|لذلك|فلهذا|وبالله التوفيق|قررت الدائره|وبه تقضي|بالزام|برفض|بتاييد"
    r"|بثبوت|بعدم اختصاص|بانقضاء|فاصدرت الدائره|حكمها|والله الموفق|لما هو موضح في الاسباب"
)


def _read_dump(path: Path) -> tuple[str, str, list[str]]:
    rows = path.read_text(encoding="utf-8").splitlines()
    file_name = rows[0].removeprefix("FILE ").strip()
    manifest_case = rows[1].removeprefix("CASE ").strip()
    lines: list[str] = []
    for row in rows[2:]:
        _, _, text = row.partition(": ")
        lines.append(text)
    return file_name, manifest_case, lines


def _unique(values: list[str]) -> list[str]:
    seen: list[str] = []
    for value in values:
        if value not in seen:
            seen.append(value)
    return seen


def review_block(sample: int, file_name: str, manifest_case: str, lines: list[str]) -> str:
    title = lines[0] if lines else ""
    header_year = next(
        (line for line in lines[:12] if "السنة" in line or "تاريخ النفاذ" in line), ""
    )
    courts = _unique([line for line in lines if _COURT_HINT.search(line)])[:5]
    cities = _unique([line for line in lines if _CITY_HINT.search(line)])[:4]
    headings = [
        f"{heading_key(line)}@{index}"
        for index, line in enumerate(lines)
        if heading_key(line) is not None
    ]
    fallbacks = _unique(
        [match.group(0) for line in lines for match in _FALLBACK_HINT.finditer(normalize(line))]
    )
    dates = _unique(
        [match.group(0) for line in lines for match in _DATE_HINT.finditer(normalize(line))]
    )
    compact7 = [token for token in dates if re.fullmatch(r"[0-9]{7}", token)]

    document = extract_document(KB / "judgments_pilot" / file_name)
    sections = ",".join(f"{key}:{document.sections.source[key]}" for key in CORE_SECTIONS)

    out = [
        f"### sample {sample:02d}  manifest_case={manifest_case}",
        f"TITLE: {title}",
        f"YEAR_HEADER: {header_year}",
        f"COURTS: {' || '.join(courts)}",
        f"CITIES: {' || '.join(cities)}",
        f"HEADINGS: {', '.join(headings)}",
        f"FALLBACKS: {', '.join(fallbacks)}",
        f"DATES_RAW: {' | '.join(dates)}",
        f"COMPACT7: {', '.join(compact7) if compact7 else '-'}",
        f"EXTRACT: court={document.court} | city={document.city} | "
        f"sections={sections} | dates={'|'.join(document.dates)}",
    ]
    return "\n".join(out)


def main(argv: list[str]) -> int:
    samples = [int(arg) for arg in argv] or list(range(1, 51))
    for sample in samples:
        path = CANDIDATES / f"sample_{sample:02d}.txt"
        file_name, manifest_case, lines = _read_dump(path)
        print(review_block(sample, file_name, manifest_case, lines))
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
