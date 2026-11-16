"""Validate judgment extraction against a manually verified truth file.

The truth file names the pilot PDF and the fields a human read in it. The script
extracts the same PDF and reports every mismatch. It exits non-zero when any item
fails, so it can run as a P4 gate.

Usage:
    python -X utf8 scripts/validate_extraction.py --kb ../knowledge-base
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from naib.eval.extraction import ExtractionTruthError, load_truth, validate_truth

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

    try:
        items = load_truth(args.truth)
    except ExtractionTruthError as exc:
        print(f"FAIL: {exc}")
        return 1

    results = validate_truth(items, args.kb / "judgments_pilot")
    for result in results:
        if result.passed:
            print(f"OK {result.item.id} sample {result.item.sample}")
            continue
        print(f"FAIL {result.item.id} sample {result.item.sample}")
        for mismatch in result.mismatches:
            print(f"  {mismatch}")

    passed = sum(result.passed for result in results)
    print(f"PASS: {passed}/{len(results)} truth items match the extraction")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
