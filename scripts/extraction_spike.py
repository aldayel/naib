"""Extraction spike: compare two PDF text strategies on 50 pilot judgments (fixed seed).

Strategy A  page.get_text("text") + NFKC: what a naive extractor sees.
Strategy B  the pipeline in naib.ingest.layout: lines rebuilt from character boxes, LTR runs
            repaired, paragraphs put back into reading order.

Usage: python scripts/extraction_spike.py [--sample 50] [--seed 485]
Prints a Markdown table; docs/extraction-spike.md records one run of it.
"""

import argparse
import random
import re
import statistics
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

import pymupdf

from naib.ingest.citations import extract_citation_matches
from naib.ingest.extract import parse_header
from naib.ingest.judgments import CurationDecision, case_and_year, parse_judgment
from naib.ingest.layout import extract_visual_lines, split_document
from naib.settings import get_settings
from naib.text.normalize import normalize

OPENING = normalize("تتلخص وقائع")
RULING = normalize("حكمت الدائرة")
DATE_RE = re.compile(r"(?<![0-9])([0-9]{1,4})/([0-9]{1,2})/([0-9]{1,4})(?![0-9])")


def plain_text(path: Path) -> str:
    document: Any = pymupdf.open(path)  # type: ignore[no-untyped-call]
    return unicodedata.normalize("NFKC", "\n".join(page.get_text("text") for page in document))


def plausible_dates(text: str) -> tuple[int, int]:
    """(plausible, implausible) dates: a year must be 13xx-14xx AH or 19xx-20xx."""
    good = bad = 0
    for first, _month, last in DATE_RE.findall(normalize(text)):
        year = first if len(first) == 4 else last
        if len(year) == 4 and (year[:2] in ("13", "14", "19", "20")):
            good += 1
        else:
            bad += 1
    return good, bad


def order_ok(text: str) -> bool | None:
    """True when the opening of the facts comes before the ruling, None if either is absent."""
    norm = normalize(text)
    start, end = norm.find(OPENING), norm.rfind(RULING)
    return None if start < 0 or end < 0 else start < end


def measure(paths: list[Path]) -> dict[str, Counter[str]]:
    totals: dict[str, Counter[str]] = {"A": Counter(), "B": Counter()}
    for path in paths:
        plain = plain_text(path)
        parts = split_document(extract_visual_lines(path))
        header = parse_header([line.text for line in parts.header])
        parsed = parse_judgment(path)
        logical = (
            "" if isinstance(parsed, CurationDecision) else "\n".join(parsed.sections.values())
        )
        plain_header = parse_header(plain.splitlines()[:14])
        for name, text, head in (("A", plain, plain_header), ("B", logical, header)):
            total = totals[name]
            total["files"] += 1
            total["legal_field"] += head.legal_field is not None
            total["identifier"] += head.identifier is not None
            title = plain.splitlines()[0] if name == "A" else parts.title
            total["case_and_year"] += case_and_year(title, head) is not None
            good, bad = plausible_dates(text)
            total["dates_plausible"] += good
            total["dates_implausible"] += bad
            verdict = order_ok(text)
            total["order_checked"] += verdict is not None
            total["order_correct"] += bool(verdict)
            matches = extract_citation_matches(text)
            total["citations_found"] += len(matches)
            total["citations_with_law"] += sum(match.citation.law is not None for match in matches)
        if not isinstance(parsed, CurationDecision):
            for section in ("summary", "facts", "reasons", "ruling"):
                totals["B"][f"section_{section}"] += section in parsed.sections
            totals["B"]["all_three_sections"] += {"facts", "reasons", "ruling"} <= set(
                parsed.sections
            )
            totals["B"][f"source_{parsed.section_source}"] += 1
            totals["B"]["kept"] += 1
    return totals


def token_ratio(paths: list[Path]) -> tuple[float, int, int]:
    """Tokens per word of the e5 tokenizer on real chunks, and the largest chunk in tokens."""
    from transformers import AutoTokenizer

    from naib.ingest.judgments import chunk_text

    tokenizer = AutoTokenizer.from_pretrained("intfloat/multilingual-e5-large")
    ratios: list[float] = []
    largest = 0
    chunks = 0
    for path in paths:
        parsed = parse_judgment(path)
        if isinstance(parsed, CurationDecision):
            continue
        for text in parsed.sections.values():
            for chunk in chunk_text(text):
                tokens = len(tokenizer("passage: " + chunk.text)["input_ids"])
                ratios.append(tokens / max(len(chunk.text.split()), 1))
                largest = max(largest, tokens)
                chunks += 1
    return statistics.fmean(ratios), largest, chunks


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sample", type=int, default=50)
    parser.add_argument("--seed", type=int, default=485)
    parser.add_argument("--tokens", action="store_true", help="also measure tokens per word")
    args = parser.parse_args()
    folder = get_settings().kb_path / "judgments_pilot"
    paths = random.Random(args.seed).sample(sorted(folder.glob("*.pdf")), args.sample)
    totals = measure(paths)
    a, b = totals["A"], totals["B"]
    rows = [
        ("Files", a["files"], b["files"]),
        ("Header: المعرف parsed", a["identifier"], b["identifier"]),
        ("Header: المجال القانوني parsed", a["legal_field"], b["legal_field"]),
        ("Case number and Hijri year resolved", a["case_and_year"], b["case_and_year"]),
        ("Dates with a plausible year", a["dates_plausible"], b["dates_plausible"]),
        (
            "Dates with an implausible (reversed) year",
            a["dates_implausible"],
            b["dates_implausible"],
        ),
        ("Files where both order markers exist", a["order_checked"], b["order_checked"]),
        ("... of which facts opening precedes the ruling", a["order_correct"], b["order_correct"]),
        ("Article citations found", a["citations_found"], b["citations_found"]),
        (
            "Article citations with a resolved law name",
            a["citations_with_law"],
            b["citations_with_law"],
        ),
    ]
    print(f"sample={args.sample} seed={args.seed}")
    print("| Measure | A: plain text | B: layout pipeline |")
    print("|---|---|---|")
    for label, left, right in rows:
        print(f"| {label} | {left} | {right} |")
    print()
    print("| Pipeline B only | Count |")
    print("|---|---|")
    for key in (
        "kept",
        "section_summary",
        "section_facts",
        "section_reasons",
        "section_ruling",
        "all_three_sections",
        "source_explicit",
        "source_fallback",
    ):
        print(f"| {key} | {b[key]} |")
    if args.tokens:
        ratio, largest, chunks = token_ratio(paths)
        print(f"\ntokens_per_word={ratio:.2f} largest_chunk_tokens={largest} chunks={chunks}")


if __name__ == "__main__":
    main()
