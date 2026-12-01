"""Copy the figures of one evaluation run into the web panel's results page.

The page shows numbers from ``evals/results/<run>/metrics.json``, the same file that
``naib eval report`` turns into ``docs/eval-report.md``. This script keeps only what the page
draws (manifest, per-mode summary, paired comparison, per-item rows) and writes it to
``ui/src/data/eval-summary.json``, which the UI bundles at build time. Nothing is recomputed.

Usage: python scripts/export_eval_summary.py [evals/results/2026-11-16-v2]
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]
DEFAULT_RUN = ROOT / "evals" / "results" / "2026-11-16-v2"
OUT = ROOT / "ui" / "src" / "data" / "eval-summary.json"
ROW_FIELDS = ("item_id", "mode", "use_case", "difficulty", "correct_behaviour", "tool_calls")
ROW_FIELDS += ("latency_ms", "citations_shown", "claims_dropped_final", "status", "label")


def main() -> int:
    run_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_RUN
    metrics = json.loads((run_dir / "metrics.json").read_text(encoding="utf-8"))
    manifest = {k: v for k, v in metrics["manifest"].items() if k != "items"}
    manifest["item_count"] = len(metrics["manifest"]["items"])
    manifest["run_dir"] = (
        run_dir.relative_to(ROOT).as_posix() if run_dir.is_absolute() else str(run_dir)
    )
    summary = {
        "manifest": manifest,
        "summary": metrics["summary"],
        "paired": metrics["paired"],
        "rubric": metrics["rubric"],
        "runs": [{k: row.get(k) for k in ROW_FIELDS} for row in metrics["runs"]],
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)} from {manifest['run_dir']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
