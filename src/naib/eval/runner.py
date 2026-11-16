"""Evaluation runner: every golden item x mode (agent, baseline) x repetition.

Results go to ``evals/results/<date>-<git sha>/``:

    manifest.json        model id, temperature, prompt and tool versions, budgets, item ids
    raw/<item>__<mode>__r<n>.json   one record per run: the golden item and the full run view
    grading/             blinded answers and one empty score sheet per human grader

The runner is resumable: a record that already exists is not run again, so a run stopped by
a rate limit continues where it stopped. A run that failed on the provider side is not
stored, so it is retried next time. Nothing is cached between repetitions: each repetition
calls the tools and the model again.
"""

from __future__ import annotations

import csv
import hashlib
import json
import random
import subprocess
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from naib.agent.harness import Harness
from naib.agent.prompts import PROMPT_VERSION
from naib.api.routes.runs import run_view
from naib.baseline.workflow import run_baseline
from naib.eval.metrics import RUBRIC
from naib.tools.registry import TOOLS_VERSION

MODES = ("agent", "baseline")
AUTO_ANSWER = (
    "لا توجد معلومات إضافية لدى المحامي؛ أكمل بما هو متاح واذكر ما ينقص في الأسئلة المفتوحة."
)
MAX_CONSECUTIVE_FAILURES = 3


@dataclass
class EvalProgress:
    done: int = 0
    skipped: int = 0
    failed: int = 0
    aborted: str | None = None
    errors: list[str] = field(default_factory=list)


def load_goldenset(path: Path) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = yaml.safe_load(path.read_text(encoding="utf-8"))["items"]
    return items


def select_items(items: Sequence[dict[str, Any]], limit: int | None) -> list[dict[str, Any]]:
    """All items, or a fixed spread of ``limit`` items that keeps every difficulty present."""
    if limit is None or limit >= len(items):
        return list(items)
    by_difficulty: dict[str, list[dict[str, Any]]] = {}
    for item in items:
        by_difficulty.setdefault(item["difficulty"], []).append(item)
    chosen: list[dict[str, Any]] = []
    while len(chosen) < limit:
        for group in by_difficulty.values():
            if group and len(chosen) < limit:
                chosen.append(group.pop(0))
    order = {item["id"]: index for index, item in enumerate(items)}
    return sorted(chosen, key=lambda item: order[item["id"]])


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            check=True,
            timeout=10,
        )
        return out.stdout.strip() or "nogit"
    except (OSError, subprocess.SubprocessError):
        return "nogit"


def payload_for(item: Mapping[str, Any]) -> dict[str, Any]:
    key = "question" if item["use_case"] == "UC-1" else "facts"
    return {key: item["question_ar"]}


def run_one(harness: Harness, item: Mapping[str, Any], mode: str) -> dict[str, Any]:
    """Run one item in one mode; a question to the lawyer gets a fixed neutral answer."""
    if mode == "baseline":
        run = run_baseline(harness, item["use_case"], payload_for(item))
    else:
        run = harness.start(item["use_case"], payload_for(item))
    for _ in range(3):
        if run.status != "paused":
            break
        run = harness.resume(run, AUTO_ANSWER)
    return run_view(run)


def write_manifest(
    out_dir: Path,
    harness: Harness,
    items: Sequence[Mapping[str, Any]],
    modes: Sequence[str],
    reps: int,
    goldenset: Path,
) -> dict[str, Any]:
    manifest_path = out_dir / "manifest.json"
    if manifest_path.exists():
        existing: dict[str, Any] = json.loads(manifest_path.read_text(encoding="utf-8"))
        return existing
    manifest = {
        "created": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_sha": git_sha(),
        "provider": harness.provider.name,
        "model": harness.provider.model,
        "temperature": harness.provider.temperature,
        "prompt_version": PROMPT_VERSION,
        "tools_version": TOOLS_VERSION,
        "retrieval_mode": harness.ctx.retrieval_mode,
        "budget": {
            "tool_calls": harness.budget.tool_calls,
            "tokens": harness.budget.tokens,
            "wall_clock_seconds": harness.budget.wall_clock_seconds,
        },
        "goldenset": str(goldenset).replace("\\", "/"),
        "goldenset_sha256": hashlib.sha256(goldenset.read_bytes()).hexdigest(),
        "items": [item["id"] for item in items],
        "modes": list(modes),
        "repetitions": reps,
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest


def run_eval(
    harness_factory: Callable[[], Harness],
    items: Sequence[dict[str, Any]],
    out_dir: Path,
    goldenset: Path,
    *,
    modes: Sequence[str] = MODES,
    reps: int = 5,
    log: Callable[[str], None] = print,
) -> EvalProgress:
    """Run the whole grid, writing one record per run. Safe to interrupt and run again."""
    raw = out_dir / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    progress = EvalProgress()
    harness = harness_factory()
    write_manifest(out_dir, harness, items, modes, reps, goldenset)
    consecutive = 0
    for rep in range(1, reps + 1):
        for item in items:
            for mode in modes:
                target = raw / f"{item['id']}__{mode}__r{rep}.json"
                if target.exists():
                    progress.skipped += 1
                    continue
                view = run_one(harness, item, mode)
                if view["status"] == "failed":
                    progress.failed += 1
                    consecutive += 1
                    progress.errors.append(f"{item['id']} {mode} r{rep}: {view.get('error')}")
                    log(f"FAILED {item['id']} {mode} r{rep}: {view.get('error')}")
                    if consecutive >= MAX_CONSECUTIVE_FAILURES:
                        progress.aborted = (
                            f"{consecutive} provider failures in a row: {view.get('error')}"
                        )
                        return progress
                    continue
                consecutive = 0
                record = {"item": item, "mode": mode, "rep": rep, "run": view}
                target.write_text(
                    json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8"
                )
                progress.done += 1
                result = view.get("result") or {}
                log(
                    f"{item['id']} {mode} r{rep}: {result.get('answer_type')} claims={len(result.get('claims', []))} "
                    f"tools={view['meta']['tool_calls']} tokens={view['meta']['tokens_in'] + view['meta']['tokens_out']}"
                )
    return progress


def load_records(out_dir: Path) -> list[dict[str, Any]]:
    return [
        json.loads(path.read_text(encoding="utf-8"))
        for path in sorted((out_dir / "raw").glob("*.json"))
    ]


# ---- human grading sheets ---------------------------------------------------------------
def _answer_text(result: Mapping[str, Any]) -> str:
    lines = [f"النوع: {result.get('answer_type')}", f"الملخص: {result.get('summary_ar', '')}"]
    for number, claim in enumerate(result.get("claims", []), start=1):
        lines.append(f"{number}. {claim['text_ar']}")
        for citation in claim.get("citations", []):
            source = citation["source"]
            where = (
                f"{source['law_name']}، المادة {source['article_number']}"
                if source["source_type"] == "law"
                else f"القضية {source['case_number']}/{source['year_ah']} ({source.get('outcome')})"
            )
            lines.append(f"   - [{where}] «{citation['quote']}»")
    for deadline in result.get("deadlines", []):
        lines.append(
            f"مدة: {deadline['label_ar']} — {deadline['due_date_hijri']} هـ / {deadline['due_date_gregorian']} م"
        )
    lines.extend(f"سؤال مفتوح: {question}" for question in result.get("open_questions_ar", []))
    return "\n".join(lines)


def write_grading_pack(
    out_dir: Path, records: Sequence[Mapping[str, Any]], seed: int = 485
) -> Path:
    """Write blinded answers (repetition 1) and an empty score sheet for each of two graders.

    Graders see answers labelled X and Y per item, not which mode produced them. Existing
    score sheets are never overwritten.
    """
    grading = out_dir / "grading"
    grading.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    first = [record for record in records if record["rep"] == 1]
    by_item: dict[str, list[Mapping[str, Any]]] = {}
    for record in first:
        by_item.setdefault(record["item"]["id"], []).append(record)
    key: dict[str, str] = {}
    rows: list[dict[str, str]] = []
    answers = [
        "# Blinded answers for human grading",
        "",
        "Score every criterion 0, 1 or 2; write na when it does not apply.",
        "",
    ]
    for item_id in sorted(by_item):
        group = sorted(by_item[item_id], key=lambda record: str(record["mode"]))
        labels = ["X", "Y"][: len(group)]
        rng.shuffle(labels)
        item = group[0]["item"]
        answers += [
            f"## {item_id} ({item['use_case']}, {item['difficulty']})",
            "",
            f"**السؤال:** {item['question_ar']}",
            "",
        ]
        answers += [
            f"*Expected (from the golden set):* answerable={item['answerable']}; notes: {item.get('notes', '')}",
            "",
        ]
        for label, record in sorted(zip(labels, group, strict=True)):
            blind_id = f"{item_id}-{label}"
            key[blind_id] = str(record["mode"])
            rows.append(
                {
                    "item_id": item_id,
                    "blind_id": blind_id,
                    **dict.fromkeys(RUBRIC, ""),
                    "comment": "",
                }
            )
            answers += [
                f"### {blind_id}",
                "",
                "```text",
                _answer_text(record["run"].get("result") or {}),
                "```",
                "",
            ]
    (grading / "answers.md").write_text("\n".join(answers), encoding="utf-8")
    (grading / "blind_key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    for grader in ("grader_A", "grader_B"):
        sheet = grading / f"{grader}.csv"
        if sheet.exists():
            continue
        with sheet.open("w", encoding="utf-8-sig", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=["item_id", "blind_id", *RUBRIC, "comment"])
            writer.writeheader()
            writer.writerows(sorted(rows, key=lambda row: row["blind_id"]))
    return grading
