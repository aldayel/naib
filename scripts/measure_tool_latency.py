"""Measure p50/p95 latency of each tool on the configured database.

Usage: python scripts/measure_tool_latency.py [--runs 30] [--mode lexical|hybrid]
Queries are taken from the golden set, so the numbers reflect realistic inputs.
"""

import argparse
import statistics
import time
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy import select
from sqlalchemy.orm import Session

from naib.agent.runtime import build_aliases, get_embedder, get_engine
from naib.settings import get_settings
from naib.store.models import CitationEdge, Judgment
from naib.tools.base import ToolContext
from naib.tools.registry import execute


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--mode", choices=("lexical", "hybrid"), default="hybrid")
    args = parser.parse_args()
    settings = get_settings()
    goldenset = Path("evals/goldenset/commercial.yaml").read_text(encoding="utf-8")
    questions = [item["question_ar"][:300] for item in yaml.safe_load(goldenset)["items"]]
    questions = questions[: args.runs]
    embedder = get_embedder(settings.embed_device) if args.mode == "hybrid" else None
    with Session(get_engine(settings.db_url)) as session:
        ctx = ToolContext(session, build_aliases(session, settings), embedder, args.mode)
        cases = session.scalars(
            select(Judgment.case_number).order_by(Judgment.id).limit(args.runs)
        ).all()
        edges = session.execute(
            select(CitationEdge.law_name, CitationEdge.article_number)
            .where(CitationEdge.article_number.is_not(None))
            .distinct()
            .limit(args.runs)
        ).all()
        plans: dict[str, list[dict[str, Any]]] = {
            "search_law": [{"query": q} for q in questions],
            "search_judgments": [{"query": q} for q in questions],
            "get_article": [
                {"law": "نظام المحاكم التجارية", "number": n} for n in range(1, args.runs + 1)
            ],
            "get_judgment": [{"case_number": c} for c in cases],
            "judgments_citing": [{"law": law, "article": number} for law, number in edges],
            "compute_deadline": [
                {
                    "event_date": f"1444-{1 + n % 12:02d}-10",
                    "period": 30,
                    "unit": "days",
                    "calendar": "hijri",
                }
                for n in range(args.runs)
            ],
            "ask_lawyer": [{"question": "هل يوجد شرط تحكيم في العقد؟"}] * args.runs,
        }
        if embedder is not None:
            execute(ctx, "search_law", {"query": "تسخين"})  # load the model before timing
        print(f"mode={args.mode} runs_per_tool<={args.runs}")
        print("| Tool | calls | p50 ms | p95 ms |")
        print("|---|---|---|---|")
        for name, calls in plans.items():
            timings = []
            for arguments in calls:
                start = time.perf_counter()
                execute(ctx, name, arguments)
                timings.append((time.perf_counter() - start) * 1000)
            if not timings:
                continue
            ordered = sorted(timings)
            p95 = ordered[max(0, int(0.95 * len(ordered)) - 1)]
            print(f"| {name} | {len(timings)} | {statistics.median(timings):.1f} | {p95:.1f} |")


if __name__ == "__main__":
    main()
