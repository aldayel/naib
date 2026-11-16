"""Measure section detection over the 50 sampled judgments.

Two numbers are reported:

* section-source accuracy: exact ``explicit``/``fallback``/``absent`` agreement
  with the truth file across the three core sections;
* item coverage: judgments where all three core sections are detected, whether
  explicitly or by fallback.

Usage:
    python -X utf8 scripts/measure_sections.py --kb ../knowledge-base
"""

from __future__ import annotations

import argparse
import os
from collections import Counter
from pathlib import Path

from naib.eval.extraction import load_truth
from naib.ingest.extract import extract_document
from naib.ingest.sections import CORE_SECTIONS

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--truth",
        type=Path,
        default=ROOT / "evals" / "extraction" / "pilot_truth.yaml",
        help="path to the extraction truth YAML",
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=Path(os.environ.get("NAIB_KB_PATH", ROOT.parent / "knowledge-base")),
        help="path to the knowledge-base directory",
    )
    args = parser.parse_args(argv)

    items = load_truth(args.truth)
    sources: Counter[str] = Counter()
    matches = 0
    covered = 0
    explicit_items = 0

    for item in items:
        document = extract_document(args.kb / "judgments_pilot" / item.file)
        item_sources = [
            document.sections.source.get(section, "absent") for section in CORE_SECTIONS
        ]
        sources.update(item_sources)
        matches += sum(
            actual == item.sections[section]
            for section, actual in zip(CORE_SECTIONS, item_sources, strict=True)
        )
        if all(source != "absent" for source in item_sources):
            covered += 1
        if all(source == "explicit" for source in item_sources):
            explicit_items += 1

    slots = len(items) * len(CORE_SECTIONS)
    covered_pct = 100.0 * covered / len(items)
    explicit_pct = 100.0 * explicit_items / len(items)
    print(f"samples: {len(items)}")
    print(f"section slots: {slots}")
    print(f"source matches: {matches}/{slots} ({100.0 * matches / slots:.1f}%)")
    print(f"items with all three sections detected: {covered}/{len(items)} ({covered_pct:.1f}%)")
    print(f"all three sections explicit: {explicit_items}/{len(items)} ({explicit_pct:.1f}%)")
    for source in ("explicit", "fallback", "absent"):
        print(f"{source}: {sources[source]}")
    return 0 if covered == len(items) else 1


if __name__ == "__main__":
    raise SystemExit(main())
