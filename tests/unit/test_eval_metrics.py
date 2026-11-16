# mypy: disable-error-code="index,union-attr,arg-type"
"""Evaluation metrics, the runner's bookkeeping and the report, on hand-built records."""

import json
from pathlib import Path
from typing import Any

import pytest

from naib.eval.metrics import (
    aggregate,
    bootstrap_ci,
    cohen_kappa,
    estimated_cost,
    paired_difference,
    percentile,
    read_grades,
    retrieval_scores,
    retrieved_sources,
    rubric_summary,
    score_run,
    source_matches,
)
from naib.eval.report import build_report
from naib.eval.runner import select_items, write_grading_pack

LAW = "نظام المحاكم التجارية"
EXPECTED = {"type": "law", "law_name": LAW, "article_number": "الثلاثون"}


def law_source(article: int, source_id: str = "L1") -> dict[str, Any]:
    return {
        "source_id": source_id,
        "source_type": "law",
        "law_name": LAW,
        "article_number": article,
    }


def record(
    item_id: str = "GS-1",
    mode: str = "agent",
    rep: int = 1,
    *,
    answerable: bool = True,
    cited: list[dict[str, Any]] | None = None,
    retrieved: list[dict[str, Any]] | None = None,
    first_pass: tuple[int, int] = (1, 1),
    tools: int = 3,
    deadlines: list[dict[str, str]] | None = None,
    expected_deadline: dict[str, str] | None = None,
) -> dict[str, Any]:
    cited = cited if cited is not None else []
    claims = [
        {"text_ar": "ادعاء", "citations": [{"source": source, "quote": "اقتباس"}]}
        for source in cited
    ]
    item: dict[str, Any] = {
        "id": item_id,
        "use_case": "UC-1",
        "difficulty": "easy" if answerable else "not_in_corpus",
        "answerable": answerable,
        "question_ar": "سؤال",
        "expected_sources": [EXPECTED] if answerable else [],
    }
    if expected_deadline:
        item["expected_deadline"] = expected_deadline
    passed, checked = first_pass
    return {
        "item": item,
        "mode": mode,
        "rep": rep,
        "run": {
            "status": "completed",
            "result": {
                "answer_type": "answer" if cited else "not_found",
                "label": None,
                "summary_ar": "ملخص",
                "claims": claims,
                "deadlines": deadlines or [],
                "open_questions_ar": [],
            },
            "gate_report": {
                "first_pass": {
                    "citations_checked": checked,
                    "citations_passed": passed,
                    "claims_checked": checked,
                    "claims_passed": passed,
                },
                "final": {"claims_dropped": checked - passed},
            },
            "trace": [
                {
                    "seq": 1,
                    "tool": "search_law",
                    "args": {"query": "س"},
                    "error": None,
                    "latency_ms": 5,
                    "result_count": len(retrieved or []),
                    "result": {"results": retrieved or []},
                }
            ],
            "meta": {
                "tool_calls": tools,
                "llm_calls": tools + 1,
                "tokens_in": 1000,
                "tokens_out": 100,
                "latency_ms": 2000 * tools,
            },
        },
    }


@pytest.mark.unit
def test_source_matching_uses_law_name_and_parsed_article() -> None:
    assert source_matches(EXPECTED, law_source(30))
    assert not source_matches(EXPECTED, law_source(31))
    assert not source_matches(EXPECTED, {**law_source(30), "law_name": "نظام الشركات"})
    judgment = {"type": "judgment", "case_number": "439308887/1443"}
    assert source_matches(judgment, {"case_number": "439308887", "year_ah": "1443"})
    assert not source_matches(judgment, {"case_number": "439308887", "year_ah": "1444"})


@pytest.mark.unit
def test_retrieval_scores_use_the_rank_of_the_expected_source() -> None:
    found = [law_source(1, "L1"), law_source(30, "L2"), law_source(5, "L3")]

    scores = retrieval_scores([EXPECTED], found)

    assert scores == {
        "hit_at_10": 1.0,
        "hit_anywhere": 1.0,
        "mrr": 0.5,
        "ndcg_at_10": pytest.approx(0.6309, abs=1e-3),
    }
    assert retrieval_scores([EXPECTED], [law_source(1)])["mrr"] == 0.0
    late = [law_source(1, f"L{i}") for i in range(12)] + [law_source(30, "L99")]
    assert retrieval_scores([EXPECTED], late)["hit_at_10"] == 0.0
    assert retrieval_scores([EXPECTED], late)["hit_anywhere"] == 1.0


@pytest.mark.unit
def test_retrieved_sources_are_unique_and_in_order() -> None:
    run = record(retrieved=[law_source(1, "L1"), law_source(30, "L2"), law_source(1, "L1")])["run"]

    assert [source["source_id"] for source in retrieved_sources(run)] == ["L1", "L2"]


@pytest.mark.unit
def test_score_run_for_an_answerable_item() -> None:
    hit = score_run(record(cited=[law_source(30)], retrieved=[law_source(30)]))
    miss = score_run(record(cited=[law_source(31)], retrieved=[law_source(31)]))
    silent = score_run(record(cited=[]))

    assert hit["correct_behaviour"] is True and hit["expected_source_cited"] is True
    assert miss["correct_behaviour"] is False and miss["answered"] is True
    assert silent["wrongly_abstained"] is True and silent["correct_behaviour"] is False
    assert hit["hit_at_10"] == 1.0 and hit["tool_calls"] == 3


@pytest.mark.unit
def test_score_run_for_a_not_in_corpus_item() -> None:
    abstained = score_run(record(answerable=False, cited=[]))
    answered = score_run(record(answerable=False, cited=[law_source(30)]))

    assert abstained["abstained_correctly"] is True and abstained["correct_behaviour"] is True
    assert answered["abstained_correctly"] is False and answered["correct_behaviour"] is False
    assert "hit_at_10" not in abstained and abstained["expected_source_cited"] is None


@pytest.mark.unit
def test_score_run_checks_the_expected_deadline() -> None:
    expected = {"due_date_hijri": "1444-04-15", "due_date_gregorian": "2022-11-09"}
    right = record(
        cited=[law_source(30)],
        deadlines=[{"label_ar": "م", **expected}],
        expected_deadline=expected,
    )
    wrong = record(cited=[law_source(30)], deadlines=[], expected_deadline=expected)

    assert score_run(right)["expected_deadline_given"] is True
    assert score_run(wrong)["expected_deadline_given"] is False
    assert score_run(record())["expected_deadline_given"] is None


@pytest.mark.unit
def test_aggregate_reports_rates_reliability_and_cost() -> None:
    rows = [
        score_run(record("GS-1", rep=1, cited=[law_source(30)], first_pass=(2, 2))),
        score_run(record("GS-1", rep=2, cited=[law_source(31)], first_pass=(1, 2))),
        score_run(record("GS-2", rep=1, cited=[law_source(30)], first_pass=(1, 1), tools=5)),
        score_run(record("GS-2", rep=2, cited=[law_source(30)], first_pass=(1, 1), tools=5)),
        score_run(record("GS-3", rep=1, answerable=False, cited=[], first_pass=(0, 0))),
        score_run(record("GS-3", rep=2, answerable=False, cited=[], first_pass=(0, 0))),
    ]

    summary = aggregate(rows)

    assert (summary["runs"], summary["items"], summary["repetitions"]) == (6, 3, 2)
    assert summary["correct_behaviour"]["mean"] == pytest.approx((0.5 + 1 + 1) / 3)
    assert summary["expected_source_cited"]["items"] == 2
    assert summary["abstention_correct"]["mean"] == 1.0
    assert summary["citation_precision_before_gate"] == pytest.approx(5 / 6)
    assert summary["unsupported_claim_rate_before_gate"] == pytest.approx(1 / 6)
    assert summary["reliability"]["pass_all_runs"] == pytest.approx(2 / 3)
    assert summary["reliability"]["unstable_items"] == ["GS-1"]
    assert summary["cost"]["tool_calls_mean"] == pytest.approx((3 + 3 + 5 + 5 + 3 + 3) / 6)
    assert summary["cost"]["latency_ms_p95"] == 10_000


@pytest.mark.unit
def test_paired_difference_compares_the_same_items() -> None:
    agent = [
        score_run(record("GS-1", cited=[law_source(30)])),
        score_run(record("GS-2", cited=[law_source(31)])),
    ]
    baseline = [
        score_run(record("GS-1", "baseline", cited=[law_source(31)])),
        score_run(record("GS-2", "baseline", cited=[law_source(30)])),
        score_run(record("GS-9", "baseline", cited=[law_source(30)])),
    ]

    result = paired_difference(agent, baseline, "correct_behaviour")

    assert result["items"] == 2 and result["mean_difference"] == 0.0
    assert result["agent_better"] == ["GS-1"] and result["baseline_better"] == ["GS-2"]


@pytest.mark.unit
def test_bootstrap_interval_is_seeded_and_brackets_the_mean() -> None:
    values = [0.0, 1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 0.0]

    interval = bootstrap_ci(values)

    assert interval == bootstrap_ci(values)
    assert interval is not None and interval[0] <= sum(values) / len(values) <= interval[1]
    assert bootstrap_ci([1.0]) is None


@pytest.mark.unit
def test_percentile_cost_and_kappa() -> None:
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.5) == 5
    assert percentile([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 0.95) == 10
    assert percentile([], 0.5) is None
    assert (
        estimated_cost(
            1_000_000, 500_000, {"input_per_million_tokens": 2, "output_per_million_tokens": 4}
        )
        == 4.0
    )
    assert estimated_cost(10, 10, {"input_per_million_tokens": None}) is None
    assert cohen_kappa([0, 1, 2, 2], [0, 1, 2, 2]) == 1.0
    assert cohen_kappa([0, 0, 1, 1], [0, 1, 0, 1]) == 0.0
    assert cohen_kappa([], []) is None and cohen_kappa([1, 1], [1, 1]) is None


@pytest.mark.unit
def test_select_items_keeps_every_difficulty_and_the_original_order() -> None:
    items = [
        {"id": f"GS-{i}", "difficulty": d}
        for i, d in enumerate(["easy"] * 5 + ["contested"] * 3 + ["not_in_corpus"] * 2)
    ]

    chosen = select_items(items, 6)

    assert len(chosen) == 6 and {item["difficulty"] for item in chosen} == {
        "easy",
        "contested",
        "not_in_corpus",
    }
    assert [item["id"] for item in chosen] == sorted(
        (item["id"] for item in chosen), key=lambda x: int(x[3:])
    )
    assert select_items(items, None) == items and select_items(items, 99) == items


@pytest.mark.unit
def test_grading_pack_is_blinded_and_report_reads_the_scores(tmp_path: Path) -> None:
    records = [
        record("GS-1", "agent", cited=[law_source(30)], retrieved=[law_source(30)]),
        record("GS-1", "baseline", cited=[law_source(31)], retrieved=[law_source(31)]),
        record("GS-2", "agent", answerable=False, cited=[]),
        record("GS-2", "baseline", answerable=False, cited=[law_source(30)]),
    ]
    raw = tmp_path / "raw"
    raw.mkdir()
    for item in records:
        name = f"{item['item']['id']}__{item['mode']}__r1.json"
        (raw / name).write_text(json.dumps(item, ensure_ascii=False), encoding="utf-8")
    manifest = {
        "provider": "fake",
        "model": "m",
        "temperature": 0.0,
        "prompt_version": "v1",
        "tools_version": "tools.v1",
        "retrieval_mode": "lexical",
        "budget": {"tool_calls": 12, "tokens": 1, "wall_clock_seconds": 1},
        "goldenset": "g.yaml",
        "goldenset_sha256": "0" * 64,
        "items": ["GS-1", "GS-2"],
        "modes": ["agent", "baseline"],
        "repetitions": 1,
        "git_sha": "test",
    }
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    grading = write_grading_pack(tmp_path, records)
    key = json.loads((grading / "blind_key.json").read_text(encoding="utf-8"))
    answers = (grading / "answers.md").read_text(encoding="utf-8")

    assert sorted(key.values()) == ["agent", "agent", "baseline", "baseline"]
    assert "agent" not in answers and "baseline" not in answers  # graders cannot see the mode
    assert read_grades(grading / "grader_A.csv") == {}  # empty sheets are "not graded"

    header = "item_id,blind_id,governing_law,correct_article,relevant_judgments,correct_deadline,no_harmful_omission,comment\n"
    rows = "".join(
        f"{blind.rsplit('-', 1)[0]},{blind},2,{2 if mode == 'agent' else 0},na,na,1,\n"
        for blind, mode in key.items()
    )
    for grader in ("grader_A.csv", "grader_B.csv"):
        (grading / grader).write_text(header + rows, encoding="utf-8")
    summary = rubric_summary(
        read_grades(grading / "grader_A.csv"), read_grades(grading / "grader_B.csv"), key
    )

    assert summary["graded_by_both"] == 4 and summary["cohen_kappa"] == 1.0
    assert summary["task_success"]["agent"]["mean"] > summary["task_success"]["baseline"]["mean"]

    output = tmp_path / "report.md"
    metrics = build_report(tmp_path, output)
    report = output.read_text(encoding="utf-8")

    assert metrics["paired"]["correct_behaviour"]["agent_better"] == ["GS-1", "GS-2"]
    assert "## 7. Task success (human rubric)" in report and "Cohen's kappa" in report
    assert "Agent win" in report and "Abstention" in report
    assert (
        json.loads((tmp_path / "metrics.json").read_text(encoding="utf-8"))["summary"]["agent"][
            "runs"
        ]
        == 2
    )
