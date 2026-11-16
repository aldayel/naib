"""Validate the golden set against the law store, the judgment database and the deadline tool.

Checks, in order:
  1. structure: size, mix of difficulties, allowed values;
  2. every law phrase occurs in the named article of the named law (both law JSONL files);
  3. every judgment phrase occurs in the database text of that judgment;
  4. every ``expected_judgments`` entry exists in the database;
  5. every ``expected_deadline`` equals what compute_deadline returns for its arguments.

The script exits non-zero on the first violation, and also when the database cannot be
reached: a skipped check would look like a pass. It can run as a pre-commit or CI gate.

Usage:
    python -X utf8 scripts/validate_goldenset.py --kb ../knowledge-base
"""

from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from naib.eval.goldenset import (
    GoldensetError,
    db_judgment_lookup,
    law_files,
    load_items,
    load_law_chunks,
    validate_items,
)
from naib.settings import get_settings

ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--goldenset",
        type=Path,
        default=ROOT / "evals" / "goldenset" / "commercial.yaml",
        help="path to the golden-set YAML",
    )
    parser.add_argument(
        "--kb",
        type=Path,
        default=Path(os.environ.get("NAIB_KB_PATH", ROOT.parent / "knowledge-base")),
        help="path to the knowledge-base directory",
    )
    args = parser.parse_args(argv)

    settings = get_settings()
    engine = create_engine(
        settings.db_url, connect_args={"connect_timeout": settings.db_connect_timeout_seconds}
    )
    try:
        items = load_items(args.goldenset)
        chunks = load_law_chunks(law_files(args.kb))
        with Session(engine) as session:
            proofs = validate_items(items, chunks, db_judgment_lookup(session))
    except GoldensetError as exc:
        print(f"FAIL: {exc}")
        return 1
    except SQLAlchemyError as exc:
        print(f"FAIL: the judgment database is not usable, nothing was skipped: {exc}")
        return 1
    finally:
        engine.dispose()

    for proof in proofs:
        print(f"OK {proof}")

    difficulties = Counter(item.difficulty for item in items)
    use_cases = Counter(item.use_case for item in items)
    source_types = Counter(source.type for item in items for source in item.expected_sources)
    print(
        f"PASS: {len(items)} items, {sum(source_types.values())} sources "
        f"({source_types['law']} law, {source_types['judgment']} judgment), "
        f"{sum(len(item.expected_judgments) for item in items)} expected judgments, "
        f"{sum(item.expected_deadline is not None for item in items)} deadlines; "
        f"easy={difficulties['easy']} contested={difficulties['contested']} "
        f"paraphrase={difficulties['paraphrase']} "
        f"not_in_corpus={difficulties['not_in_corpus']}; "
        f"UC-1={use_cases['UC-1']} UC-2={use_cases['UC-2']}; "
        f"{len(chunks)} law chunks loaded"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
