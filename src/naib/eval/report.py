"""Build docs/eval-report.md from stored results. No LLM, no database: only the raw records.

Every number in the report is computed here from ``<results>/raw/*.json`` and written to
``<results>/metrics.json`` first, so each figure can be traced to a file.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import yaml

from naib.eval.metrics import (
    RUBRIC,
    aggregate,
    estimated_cost,
    paired_difference,
    read_grades,
    rubric_summary,
    score_run,
)
from naib.eval.runner import load_records

PAIRED_KEYS = (
    "correct_behaviour",
    "expected_source_cited",
    "hit_at_10",
    "mrr",
    "tool_calls",
    "latency_ms",
)


def compute_metrics(results_dir: Path, pricing: Mapping[str, Any] | None = None) -> dict[str, Any]:
    records = load_records(results_dir)
    rows = [score_run(record) for record in records]
    modes = sorted({row["mode"] for row in rows})
    by_mode = {mode: [row for row in rows if row["mode"] == mode] for mode in modes}
    summary = {mode: aggregate(mode_rows) for mode, mode_rows in by_mode.items()}
    for mode in modes:
        cost = summary[mode]["cost"]
        cost["estimated_cost_per_task"] = estimated_cost(
            cost["tokens_in_mean"] or 0, cost["tokens_out_mean"] or 0, pricing or {}
        )
    paired = {}
    if {"agent", "baseline"} <= set(modes):
        paired = {
            key: paired_difference(by_mode["agent"], by_mode["baseline"], key)
            for key in PAIRED_KEYS
        }
    grading = results_dir / "grading"
    key_path = grading / "blind_key.json"
    blind_key = json.loads(key_path.read_text(encoding="utf-8")) if key_path.exists() else {}
    rubric = rubric_summary(
        read_grades(grading / "grader_A.csv"), read_grades(grading / "grader_B.csv"), blind_key
    )
    manifest = json.loads((results_dir / "manifest.json").read_text(encoding="utf-8"))
    return {
        "manifest": manifest,
        "summary": summary,
        "paired": paired,
        "rubric": rubric,
        "runs": rows,
    }


# ---- formatting -------------------------------------------------------------------------
def pct(value: float | None) -> str:
    return "n/a" if value is None else f"{100 * value:.1f}%"


def num(value: float | None, digits: int = 1) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def with_ci(rate: Mapping[str, Any], as_percent: bool = True) -> str:
    show = pct if as_percent else (lambda value: num(value, 3))
    if rate.get("mean") is None:
        return "n/a"
    interval = rate.get("ci95")
    text = show(rate["mean"])
    if interval:
        text += f" [{show(interval[0])}, {show(interval[1])}]"
    return f"{text} (n={rate['items']})"


def table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(row) + " |" for row in rows]
    return [*lines, ""]


def _trace_lines(record: Mapping[str, Any]) -> list[str]:
    run = record["run"]
    lines = [f"- Question: {record['item']['question_ar']}"]
    for call in run["trace"]:
        args = json.dumps(call["args"], ensure_ascii=False)
        outcome = (
            f"error `{call['error']}`" if call["error"] else f"{call['result_count']} result(s)"
        )
        lines.append(
            f"- step {call['seq']}: `{call['tool']}` {args} -> {outcome}, {call['latency_ms']} ms"
        )
    gate = (run.get("gate_report") or {}).get("final") or {}
    first = (run.get("gate_report") or {}).get("first_pass") or {}
    result = run.get("result") or {}
    lines.append(
        f"- gate: first pass {first.get('citations_passed', 0)}/{first.get('citations_checked', 0)} citations valid; "
        f"final answer `{result.get('answer_type')}` with {len(result.get('claims', []))} verified claim(s), "
        f"{gate.get('claims_dropped', 0)} dropped"
    )
    for claim in result.get("claims", [])[:3]:
        for citation in claim.get("citations", [])[:1]:
            source = citation["source"]
            where = (
                f"{source['law_name']} م{source['article_number']}"
                if source["source_type"] == "law"
                else f"قضية {source['case_number']}/{source['year_ah']}"
            )
            lines.append(
                f"  - claim: {claim['text_ar'][:140]} — [{where}] «{citation['quote'][:90]}»"
            )
    return lines


def pick_traces(
    records: Sequence[Mapping[str, Any]], rows: Sequence[Mapping[str, Any]]
) -> list[tuple[str, Mapping[str, Any]]]:
    """One agent win, one agent loss and one abstention, chosen by fixed rules (rep 1)."""
    score = {(row["item_id"], row["mode"], row["rep"]): row for row in rows}
    lookup = {(r["item"]["id"], r["mode"], r["rep"]): r for r in records}
    picks: list[tuple[str, Mapping[str, Any]]] = []

    def first_item(condition: Any) -> str | None:
        for item_id in sorted({row["item_id"] for row in rows}):
            agent, baseline = score.get((item_id, "agent", 1)), score.get((item_id, "baseline", 1))
            if agent and condition(agent, baseline):
                return str(item_id)
        return None

    win = first_item(
        lambda a, b: (
            b is not None
            and a["answerable"]
            and a["correct_behaviour"]
            and not b["correct_behaviour"]
        )
    )
    loss = first_item(
        lambda a, b: (
            b is not None
            and a["answerable"]
            and not a["correct_behaviour"]
            and b["correct_behaviour"]
        )
    )
    abstain = first_item(lambda a, b: not a["answerable"])
    for title, item_id in (
        ("Agent win (agent cited the expected source, baseline did not)", win),
        ("Agent loss (baseline cited the expected source, agent did not)", loss),
        ("Abstention (question outside the corpus)", abstain),
    ):
        if item_id is not None:
            picks.append((f"{title}: {item_id}", lookup[(item_id, "agent", 1)]))
    return picks


def render(
    metrics: Mapping[str, Any], records: Sequence[Mapping[str, Any]], results_dir: Path
) -> str:
    manifest, summary, paired = metrics["manifest"], metrics["summary"], metrics["paired"]
    modes = [mode for mode in ("agent", "baseline") if mode in summary]
    where = str(results_dir).replace("\\", "/")
    lines = [
        "# Evaluation report: agent versus fixed workflow",
        "",
        f"Generated by `naib eval report` from `{where}/raw/` without calling the model again.",
        f"All figures below are also in `{where}/metrics.json`.",
        "",
        "## 1. Run manifest",
        "",
    ]
    lines += table(
        ["Field", "Value"],
        [
            ["Provider / model", f"{manifest['provider']} / `{manifest['model']}`"],
            ["Temperature", str(manifest["temperature"])],
            [
                "Prompt version / tools version",
                f"{manifest['prompt_version']} / {manifest['tools_version']}",
            ],
            ["Retrieval mode", manifest["retrieval_mode"]],
            [
                "Budgets",
                f"{manifest['budget']['tool_calls']} tool calls, {manifest['budget']['tokens']} tokens",
            ],
            [
                "Golden set",
                f"`{manifest['goldenset']}` sha256 `{manifest['goldenset_sha256'][:12]}`",
            ],
            [
                "Planned grid",
                f"{len(manifest['items'])} items x {len(manifest['modes'])} modes x {manifest['repetitions']} repetition(s)",
            ],
            ["Runs stored", ", ".join(f"{mode}: {summary[mode]['runs']}" for mode in modes)],
            ["Git commit", manifest["git_sha"]],
        ],
    )
    planned = len(manifest["items"]) * manifest["repetitions"]
    if any(summary[mode]["runs"] < planned for mode in modes):
        lines += [
            "> **Incomplete grid.** Fewer runs are stored than planned; the numbers cover only the stored runs.",
            "",
        ]

    def row(label: str, getter: Any) -> list[str]:
        return [label, *[getter(summary[mode]) for mode in modes]]

    lines += [
        "## 2. Headline comparison",
        "",
        "Rates are means over items (each item averaged over its repetitions) with a 95% bootstrap interval.",
        "",
    ]
    lines += table(
        ["Metric", *modes],
        [
            row(
                "Correct behaviour, proxy (cites the expected source, or abstains when unanswerable)",
                lambda s: with_ci(s["correct_behaviour"]),
            ),
            row(
                "Expected source cited (answerable items)",
                lambda s: with_ci(s["expected_source_cited"]),
            ),
            row(
                "Abstention correct (not-in-corpus items)",
                lambda s: with_ci(s["abstention_correct"]),
            ),
            row("Wrongly abstained (answerable items)", lambda s: with_ci(s["wrongly_abstained"])),
            row(
                "Expected deadline given (items with a deadline)",
                lambda s: with_ci(s["expected_deadline_given"]),
            ),
            row("Expected similar judgment cited", lambda s: with_ci(s["expected_judgment_cited"])),
            row("Clarification rate (ask_lawyer used)", lambda s: pct(s["clarification_rate"])),
        ],
    )
    lines += [
        "The proxy is computed by code from the golden set. It is not task success; task success is the human rubric in section 7.",
        "",
    ]

    lines += ["## 3. Retrieval (expected source in the tool results of the run)", ""]
    lines += table(
        ["Metric", *modes],
        [
            row("hit@10", lambda s: with_ci(s["retrieval"]["hit_at_10"])),
            row("hit anywhere in the run", lambda s: with_ci(s["retrieval"]["hit_anywhere"])),
            row("MRR", lambda s: with_ci(s["retrieval"]["mrr"], False)),
            row("nDCG@10", lambda s: with_ci(s["retrieval"]["ndcg_at_10"], False)),
        ],
    )
    lines += ["## 4. Citation faithfulness", ""]
    lines += table(
        ["Metric", *modes],
        [
            row(
                "Citation precision BEFORE the gate (measures the model)",
                lambda s: pct(s["citation_precision_before_gate"]),
            ),
            row(
                "Unsupported-claim rate before the gate",
                lambda s: pct(s["unsupported_claim_rate_before_gate"]),
            ),
            row(
                "Claims dropped after the repair round",
                lambda s: str(s["claims_dropped_after_repair"]),
            ),
            row(
                "Citations shown to the lawyer (all gate-verified)",
                lambda s: str(s["citations_shown"]),
            ),
            row(
                "Citation precision AFTER the gate",
                lambda s: "100% by construction" if s["citations_shown"] else "n/a",
            ),
        ],
    )
    lines += [
        "After the gate, precision is 100% by construction: `VerifiedAnswer.claims` only ever holds citations that",
        "passed `agent/citation_gate.py`. The unit tests in `tests/unit/test_citation_gate.py` are the evidence for that",
        "claim, not this table.",
        "",
        "## 5. Reliability over repetitions",
        "",
    ]
    lines += table(
        ["Metric", *modes],
        [
            row("Repetitions per item", lambda s: str(s["repetitions"])),
            row(
                "Items passing in ALL repetitions", lambda s: pct(s["reliability"]["pass_all_runs"])
            ),
            row(
                "Items passing in at least one repetition",
                lambda s: pct(s["reliability"]["pass_any_run"]),
            ),
            row("Mean pass rate", lambda s: pct(s["reliability"]["mean_pass_rate"])),
            row(
                "Variance of pass rate across items",
                lambda s: num(s["reliability"]["variance_across_items"], 3),
            ),
            row(
                "Unstable items (pass in some repetitions only)",
                lambda s: ", ".join(s["reliability"]["unstable_items"]) or "none",
            ),
            row("Runs ended by a budget", lambda s: str(s["budget_exhausted_runs"])),
        ],
    )
    lines += ["## 6. Cost", ""]
    lines += table(
        ["Metric (per task)", *modes],
        [
            row("Tool calls, mean", lambda s: num(s["cost"]["tool_calls_mean"])),
            row("LLM calls, mean", lambda s: num(s["cost"]["llm_calls_mean"])),
            row("Input tokens, mean", lambda s: num(s["cost"]["tokens_in_mean"], 0)),
            row("Output tokens, mean", lambda s: num(s["cost"]["tokens_out_mean"], 0)),
            row("Latency p50 (s)", lambda s: num((s["cost"]["latency_ms_p50"] or 0) / 1000)),
            row("Latency p95 (s)", lambda s: num((s["cost"]["latency_ms_p95"] or 0) / 1000)),
            row(
                "Estimated cost",
                lambda s: (
                    "not priced (see evals/pricing.yaml)"
                    if s["cost"]["estimated_cost_per_task"] is None
                    else f"{s['cost']['estimated_cost_per_task']:.4f}"
                ),
            ),
        ],
    )
    lines += [
        "Latency includes the pause the provider adapter inserts between requests to respect rate limits.",
        "",
    ]

    rubric = metrics["rubric"]
    lines += ["## 7. Task success (human rubric)", ""]
    if rubric["graded_by_both"] == 0:
        lines += [
            "**Pending.** No answer has been scored by both graders yet. Task success is graded by two people",
            f"(0-2 on: {', '.join(RUBRIC)}) on the blinded answers in `{where}/grading/answers.md`,",
            f"entered in `{where}/grading/grader_A.csv` and `grader_B.csv`. Run `naib eval report` again after",
            "grading; this section then shows the mean score per mode and Cohen's kappa. No model grades anything.",
            "",
        ]
    else:
        lines += table(
            ["Mode", "Mean rubric score (share of maximum)", "Answers graded"],
            [
                [mode, with_ci({**value, "items": value["answers"]}), str(value["answers"])]
                for mode, value in rubric["task_success"].items()
            ],
        )
        lines += [
            f"Cohen's kappa between the two graders: {num(rubric['cohen_kappa'], 3)} over {rubric['graded_by_both']} answers.",
            "",
        ]

    if paired:
        lines += ["## 8. Paired comparison per item (agent minus baseline)", ""]
        lines += table(
            ["Metric", "Mean difference [95% CI]", "Agent better on", "Baseline better on"],
            [
                [
                    key,
                    f"{num(value['mean_difference'], 3)}"
                    + (
                        f" [{num(value['ci95'][0], 3)}, {num(value['ci95'][1], 3)}]"
                        if value["ci95"]
                        else ""
                    ),
                    ", ".join(value["agent_better"]) or "none",
                    ", ".join(value["baseline_better"]) or "none",
                ]
                for key, value in paired.items()
            ],
        )
        behaviour = paired["correct_behaviour"]
        lines += ["### Where the agent loses", ""]
        if behaviour["baseline_better"]:
            lines += [
                f"On the proxy, the baseline did better on {len(behaviour['baseline_better'])} item(s): {', '.join(behaviour['baseline_better'])}.",
                "",
            ]
        else:
            lines += [
                "On the proxy, there is no item where the baseline did better than the agent in this run.",
                "",
            ]
        interval = behaviour["ci95"]
        if interval and interval[0] <= 0 <= interval[1]:
            lines += [
                "The interval of the difference includes zero: this run does not show a reliable difference in correctness between the two.",
                "",
            ]
        cost_note = paired["tool_calls"]["mean_difference"]
        latency_note = paired["latency_ms"]["mean_difference"]
        lines += [
            f"The agent used {num(cost_note)} more tool calls and {num((latency_note or 0) / 1000)} more seconds per task on average.",
            "",
        ]

    lines += ["## 9. Per-item results (repetition means)", ""]
    item_rows = []
    rows = metrics["runs"]
    for item_id in manifest["items"]:
        cells = [item_id]
        mine = [r for r in rows if r["item_id"] == item_id]
        if not mine:
            continue
        cells.append(f"{mine[0]['use_case']} / {mine[0]['difficulty']}")
        for mode in modes:
            runs = [r for r in mine if r["mode"] == mode]
            if not runs:
                cells += ["-", "-"]
                continue
            passed = sum(bool(r["correct_behaviour"]) for r in runs)
            cells += [f"{passed}/{len(runs)}", num(sum(r["tool_calls"] for r in runs) / len(runs))]
        item_rows.append(cells)
    header = ["Item", "Use case / difficulty"]
    for mode in modes:
        header += [f"{mode}: proxy pass", f"{mode}: tool calls"]
    lines += table(header, item_rows)

    lines += ["## 10. Annotated traces", ""]
    for title, record in pick_traces(records, rows):
        lines += [f"### {title}", "", *_trace_lines(record), ""]

    lines += [
        "## 11. How to read these numbers",
        "",
        "- The golden set was written by the team, who are not lawyers; expected sources are anchored to verbatim",
        "  text, and items needing practitioner review are listed in `docs/goldenset-review.md`.",
        "- The proxy only checks that the expected article or judgment is among the verified citations. A correct",
        "  answer that relies on a different valid article counts as a miss; a cited expected article does not prove",
        "  the reasoning around it is right. Only the human rubric measures that.",
        "- With few items and repetitions the intervals are wide; read the paired column before the headline means.",
        "- The corpus is the pilot: commercial laws plus about 5,000 judgments of 1443-1444 AH.",
        "",
        "## 12. Reproduce",
        "",
        "```text",
        f"naib eval report --results {where}        # this report, from stored results, no LLM calls",
        "naib eval run --small                      # 10 items, 1 repetition (nightly)",
        "naib eval run                              # full grid: all items, 5 repetitions",
        "```",
        "",
    ]
    return "\n".join(lines)


def build_report(
    results_dir: Path, output: Path, pricing_path: Path | None = None
) -> dict[str, Any]:
    pricing = (
        yaml.safe_load(pricing_path.read_text(encoding="utf-8"))
        if pricing_path and pricing_path.exists()
        else {}
    )
    metrics = compute_metrics(results_dir, pricing or {})
    (results_dir / "metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=1), encoding="utf-8"
    )
    output.write_text(render(metrics, load_records(results_dir), results_dir), encoding="utf-8")
    return metrics
