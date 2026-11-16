"""Evaluation metrics. Pure functions over stored run records; nothing here calls an LLM.

A *record* is one stored run: ``{"item": golden item, "mode", "rep", "run": run view}``.
Per-run numbers come from ``score_run``; ``aggregate`` and ``paired_difference`` summarise
them per mode with bootstrap confidence intervals over items.

Two kinds of "success" are kept apart on purpose:

- ``expected_source_cited`` and ``correct_behaviour`` are computed by code from the golden
  set. They are a proxy and are reported as a proxy.
- Task success is the human rubric (two graders, 0-2 per criterion). It is read from the
  grading CSV files and is never produced by a model.
"""

from __future__ import annotations

import csv
import math
import random
import statistics
from collections.abc import Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from naib.ingest.ordinals import parse_article_number
from naib.text.normalize import normalize

RUBRIC = (
    "governing_law",
    "correct_article",
    "relevant_judgments",
    "correct_deadline",
    "no_harmful_omission",
)
K = 10


# ---- matching expected sources ----------------------------------------------------------
def _article(value: Any) -> int | None:
    if isinstance(value, int):
        return value
    return parse_article_number(str(value)) if value is not None else None


def source_matches(expected: Mapping[str, Any], found: Mapping[str, Any]) -> bool:
    """True when a retrieved or cited source is the expected law article or judgment."""
    if expected.get("type") == "law":
        return (
            found.get("law_name") is not None
            and normalize(str(found["law_name"])) == normalize(str(expected["law_name"]))
            and found.get("article_number") == _article(expected.get("article_number"))
        )
    number, _, year = str(expected.get("case_number", "")).partition("/")
    return str(found.get("case_number")) == number and str(found.get("year_ah")) == year


def retrieved_sources(run: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Every source the tools returned, in order of first appearance."""
    seen: dict[str, dict[str, Any]] = {}
    for call in run.get("trace", []):
        result = call.get("result") or {}
        for item in [*result.get("results", []), *result.get("sections", [])]:
            source_id = item.get("source_id")
            if source_id and source_id not in seen:
                seen[source_id] = {**result, **item} if "sections" in result else item
    return list(seen.values())


# ---- retrieval --------------------------------------------------------------------------
def retrieval_scores(
    expected: Sequence[Mapping[str, Any]], found: Sequence[Mapping[str, Any]]
) -> dict[str, float]:
    """hit@10, reciprocal rank and nDCG@10 of the expected sources in the retrieved list."""
    relevance = [any(source_matches(e, item) for e in expected) for item in found]
    first = next((rank for rank, hit in enumerate(relevance, start=1) if hit), None)
    dcg = sum(1 / math.log2(rank + 1) for rank, hit in enumerate(relevance[:K], start=1) if hit)
    ideal = sum(1 / math.log2(rank + 1) for rank in range(1, min(len(expected), K) + 1))
    return {
        "hit_at_10": float(any(relevance[:K])),
        "hit_anywhere": float(any(relevance)),
        "mrr": 1 / first if first else 0.0,
        "ndcg_at_10": min(dcg / ideal, 1.0) if ideal else 0.0,
    }


# ---- one run ----------------------------------------------------------------------------
def score_run(record: Mapping[str, Any]) -> dict[str, Any]:
    """All per-run metrics of one record."""
    item, run = record["item"], record["run"]
    result = run.get("result") or {}
    gate = run.get("gate_report") or {}
    first, final = gate.get("first_pass") or {}, gate.get("final") or {}
    claims = result.get("claims", [])
    cited = [c["source"] for claim in claims for c in claim.get("citations", [])]
    expected = item.get("expected_sources", [])
    answerable = bool(item.get("answerable", True))
    answered = result.get("answer_type") == "answer" and bool(cited)
    source_cited = any(source_matches(e, s) for e in expected for s in cited)
    deadline = item.get("expected_deadline")
    deadline_ok = None
    if deadline:
        deadline_ok = any(
            d.get("due_date_hijri") == deadline["due_date_hijri"]
            and d.get("due_date_gregorian") == deadline["due_date_gregorian"]
            for d in result.get("deadlines", [])
        )
    wanted_judgments = [
        {"type": "judgment", "case_number": c} for c in item.get("expected_judgments", [])
    ]
    judgment_hit = None
    if wanted_judgments:
        judgment_hit = any(source_matches(e, s) for e in wanted_judgments for s in cited)
    meta = run.get("meta", {})
    scores: dict[str, Any] = {
        "item_id": item["id"],
        "mode": record["mode"],
        "rep": record["rep"],
        "use_case": item["use_case"],
        "difficulty": item["difficulty"],
        "answerable": answerable,
        "status": run.get("status"),
        "label": result.get("label"),
        "answered": answered,
        # Proxy for correctness: abstain on unanswerable items, cite the expected source otherwise.
        "correct_behaviour": (not answered) if not answerable else source_cited,
        "expected_source_cited": source_cited if answerable else None,
        "abstained_correctly": (not answered) if not answerable else None,
        "wrongly_abstained": (not answered) if answerable else None,
        "expected_deadline_given": deadline_ok,
        "expected_judgment_cited": judgment_hit,
        "asked_lawyer": any(
            call["tool"] == "ask_lawyer" and not call.get("error") for call in run.get("trace", [])
        ),
        "citations_before_gate": first.get("citations_checked", 0),
        "citations_valid_before_gate": first.get("citations_passed", 0),
        "claims_before_gate": first.get("claims_checked", 0),
        "claims_failed_before_gate": first.get("claims_checked", 0) - first.get("claims_passed", 0),
        "claims_dropped_final": final.get("claims_dropped", 0),
        "citations_shown": len(cited),
        "tool_calls": meta.get("tool_calls", 0),
        "llm_calls": meta.get("llm_calls", 0),
        "tokens_in": meta.get("tokens_in", 0),
        "tokens_out": meta.get("tokens_out", 0),
        "latency_ms": meta.get("latency_ms", 0),
    }
    if answerable and expected:
        scores.update(retrieval_scores(expected, retrieved_sources(run)))
    return scores


# ---- aggregation ------------------------------------------------------------------------
def _mean(values: Iterable[Any]) -> float | None:
    numbers = [float(value) for value in values if value is not None]
    return statistics.fmean(numbers) if numbers else None


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def percentile(values: Sequence[float], fraction: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, math.ceil(fraction * len(ordered)) - 1)]


def by_item(rows: Sequence[Mapping[str, Any]], key: str) -> dict[str, float]:
    """Mean of ``key`` per item over its repetitions (items without a value are left out)."""
    grouped: dict[str, list[float]] = {}
    for row in rows:
        if row.get(key) is not None:
            grouped.setdefault(row["item_id"], []).append(float(row[key]))
    return {item: statistics.fmean(values) for item, values in grouped.items()}


def bootstrap_ci(
    values: Sequence[float], seed: int = 485, draws: int = 2000
) -> tuple[float, float] | None:
    """95% percentile bootstrap interval of the mean, resampling items."""
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    means = sorted(statistics.fmean(rng.choices(values, k=len(values))) for _ in range(draws))
    return means[int(0.025 * draws)], means[int(0.975 * draws) - 1]


def aggregate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """Summary of one mode. Rates are item-level means with a bootstrap interval."""

    def rate(key: str) -> dict[str, Any]:
        values = list(by_item(rows, key).values())
        return {"mean": _mean(values), "ci95": bootstrap_ci(values), "items": len(values)}

    per_item = by_item(rows, "correct_behaviour")
    reps = max((row["rep"] for row in rows), default=0)
    latencies = [float(row["latency_ms"]) for row in rows]
    return {
        "runs": len(rows),
        "items": len({row["item_id"] for row in rows}),
        "repetitions": reps,
        "failed_runs": sum(row["status"] == "failed" for row in rows),
        "budget_exhausted_runs": sum(row["label"] == "budget_exhausted" for row in rows),
        "retrieval": {key: rate(key) for key in ("hit_at_10", "hit_anywhere", "mrr", "ndcg_at_10")},
        "citation_precision_before_gate": _ratio(
            sum(row["citations_valid_before_gate"] for row in rows),
            sum(row["citations_before_gate"] for row in rows),
        ),
        "unsupported_claim_rate_before_gate": _ratio(
            sum(row["claims_failed_before_gate"] for row in rows),
            sum(row["claims_before_gate"] for row in rows),
        ),
        "claims_dropped_after_repair": sum(row["claims_dropped_final"] for row in rows),
        "citations_shown": sum(row["citations_shown"] for row in rows),
        "correct_behaviour": rate("correct_behaviour"),
        "expected_source_cited": rate("expected_source_cited"),
        "abstention_correct": rate("abstained_correctly"),
        "wrongly_abstained": rate("wrongly_abstained"),
        "expected_deadline_given": rate("expected_deadline_given"),
        "expected_judgment_cited": rate("expected_judgment_cited"),
        "clarification_rate": _mean(row["asked_lawyer"] for row in rows),
        "reliability": {
            "pass_all_runs": _mean(value == 1.0 for value in per_item.values()),
            "pass_any_run": _mean(value > 0.0 for value in per_item.values()),
            "mean_pass_rate": _mean(per_item.values()),
            "variance_across_items": statistics.pvariance(per_item.values())
            if len(per_item) > 1
            else None,
            "unstable_items": sorted(item for item, value in per_item.items() if 0.0 < value < 1.0),
        },
        "cost": {
            "tool_calls_mean": _mean(row["tool_calls"] for row in rows),
            "llm_calls_mean": _mean(row["llm_calls"] for row in rows),
            "tokens_in_mean": _mean(row["tokens_in"] for row in rows),
            "tokens_out_mean": _mean(row["tokens_out"] for row in rows),
            "latency_ms_p50": percentile(latencies, 0.5),
            "latency_ms_p95": percentile(latencies, 0.95),
        },
    }


def paired_difference(
    agent: Sequence[Mapping[str, Any]], baseline: Sequence[Mapping[str, Any]], key: str
) -> dict[str, Any]:
    """Agent minus baseline on the items both modes ran, with a paired bootstrap interval."""
    left, right = by_item(agent, key), by_item(baseline, key)
    shared = sorted(set(left) & set(right))
    differences = [left[item] - right[item] for item in shared]
    return {
        "items": len(shared),
        "mean_difference": _mean(differences),
        "ci95": bootstrap_ci(differences),
        "agent_better": [item for item in shared if left[item] > right[item]],
        "baseline_better": [item for item in shared if left[item] < right[item]],
    }


def estimated_cost(tokens_in: float, tokens_out: float, pricing: Mapping[str, Any]) -> float | None:
    """Cost of one task in the pricing file's currency, or None when no price is recorded."""
    price_in, price_out = (
        pricing.get("input_per_million_tokens"),
        pricing.get("output_per_million_tokens"),
    )
    if price_in is None or price_out is None:
        return None
    return (tokens_in * float(price_in) + tokens_out * float(price_out)) / 1_000_000


# ---- human rubric -----------------------------------------------------------------------
def cohen_kappa(first: Sequence[int], second: Sequence[int]) -> float | None:
    """Cohen's kappa for two graders' scores of the same things, or None if undefined."""
    if len(first) != len(second) or not first:
        return None
    total = len(first)
    observed = sum(a == b for a, b in zip(first, second, strict=True)) / total
    labels = set(first) | set(second)
    expected = sum((first.count(label) / total) * (second.count(label) / total) for label in labels)
    return (observed - expected) / (1 - expected) if expected < 1 else None


def read_grades(path: Path) -> dict[tuple[str, str], dict[str, int]]:
    """Read one grader's CSV; rows with any empty score are skipped (not graded yet)."""
    grades: dict[tuple[str, str], dict[str, int]] = {}
    if not path.exists():
        return grades
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            scores = {name: (row.get(name) or "").strip() for name in RUBRIC}
            if all(score in ("0", "1", "2", "na") for score in scores.values()) and any(
                score != "na" for score in scores.values()
            ):
                grades[(row["item_id"], row["blind_id"])] = {
                    name: int(score) for name, score in scores.items() if score != "na"
                }
    return grades


def rubric_summary(
    grader_a: Mapping[tuple[str, str], Mapping[str, int]],
    grader_b: Mapping[tuple[str, str], Mapping[str, int]],
    blind_key: Mapping[str, str],
) -> dict[str, Any]:
    """Mean rubric score per mode (as a share of the maximum) and inter-grader agreement."""
    shared = sorted(set(grader_a) & set(grader_b))
    pairs_a: list[int] = []
    pairs_b: list[int] = []
    per_mode: dict[str, list[float]] = {}
    for key in shared:
        criteria = sorted(set(grader_a[key]) & set(grader_b[key]))
        pairs_a.extend(grader_a[key][name] for name in criteria)
        pairs_b.extend(grader_b[key][name] for name in criteria)
        if criteria:
            both = [(grader_a[key][name] + grader_b[key][name]) / 4 for name in criteria]
            per_mode.setdefault(blind_key.get(key[1], "unknown"), []).append(statistics.fmean(both))
    return {
        "graded_by_both": len(shared),
        "graded_by_a": len(grader_a),
        "graded_by_b": len(grader_b),
        "cohen_kappa": cohen_kappa(pairs_a, pairs_b),
        "task_success": {
            mode: {
                "mean": statistics.fmean(values),
                "ci95": bootstrap_ci(values),
                "answers": len(values),
            }
            for mode, values in sorted(per_mode.items())
        },
    }
