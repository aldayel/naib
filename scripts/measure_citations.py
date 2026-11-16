"""Measure citation extraction over the 50 sampled judgments.

The law-name precision check is mechanical: every extracted law name must be an
exact member of the committed law lexicon. Article/law attachment was reviewed
by hand on this sample and is recorded in ``evals/extraction/pilot_truth.yaml``.

Usage:
    python -X utf8 scripts/measure_citations.py --kb ../knowledge-base
"""

from __future__ import annotations

import argparse
import csv
import os
import random
from collections import Counter
from pathlib import Path

from naib.ingest.citations import extract_citations
from naib.ingest.extract import extract_document
from naib.ingest.law_names import LAW_NAMES

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kb",
        type=Path,
        default=Path(os.environ.get("NAIB_KB_PATH", ROOT.parent / "knowledge-base")),
        help="path to the knowledge-base directory",
    )
    args = parser.parse_args(argv)

    rows = list(
        csv.DictReader(
            (args.kb / "manifests" / "judgments_pilot_manifest.csv").open(
                encoding="utf-8-sig", newline=""
            )
        )
    )
    indexes = sorted(random.Random(485).sample(range(len(rows)), 50))
    known_laws = set(LAW_NAMES)
    counts: Counter[str] = Counter()
    total = 0
    known = 0

    for index in indexes:
        document = extract_document(args.kb / "judgments_pilot" / rows[index]["pilot_file"])
        for citation in extract_citations("\n".join(document.lines)):
            total += 1
            if citation.law in known_laws:
                known += 1
            counts[citation.law or "<none>"] += 1

    precision = 100.0 * known / total if total else 0.0
    print(f"samples: {len(indexes)}")
    print(f"citations: {total}")
    print(f"known law names: {known}")
    print(f"law-name precision: {precision:.1f}%")
    print("--- citations by law ---")
    for law, count in counts.most_common():
        print(f"{count}\t{law}")
    return 0 if known == total else 1


if __name__ == "__main__":
    raise SystemExit(main())
