"""Retrieval metrics for the golden set: hit@10, MRR and nDCG@10."""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml
from sqlalchemy.orm import Session

from naib.ingest.ordinals import parse_article_number
from naib.retrieval.hybrid import search_laws
from naib.text.normalize import normalize


@dataclass(frozen=True)
class RetrievalScores:
    hit_at_10: float
    mrr: float
    ndcg_at_10: float
    items: int


def hit_at_k(relevances: Sequence[bool], k: int = 10) -> float:
    return 1.0 if any(relevances[:k]) else 0.0


def reciprocal_rank(relevances: Sequence[bool]) -> float:
    for rank, relevant in enumerate(relevances, start=1):
        if relevant:
            return 1.0 / rank
    return 0.0


def ndcg_at_k(relevances: Sequence[bool], k: int = 10) -> float:
    dcg = sum(
        1.0 / math.log2(rank + 1)
        for rank, relevant in enumerate(relevances[:k], start=1)
        if relevant
    )
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(sum(relevances), k) + 1))
    return dcg / ideal if ideal else 0.0


def _relevant(
    law_name: str,
    article_number: int | None,
    expected: Sequence[dict[str, Any]],
) -> bool:
    for source in expected:
        if source.get("type") != "law":
            continue
        if normalize(str(source.get("law_name", ""))) != normalize(law_name):
            continue
        expected_number = source.get("article_number")
        if isinstance(expected_number, str):
            expected_number = parse_article_number(expected_number)
        if expected_number == article_number:
            return True
    return False


def evaluate_retrieval(
    session: Session,
    goldenset_path: Path,
    *,
    embedder: Callable[[str], Sequence[float]] | None,
    mode: str,
    limit: int = 10,
) -> RetrievalScores:
    """Evaluate one retrieval mode over the law items of the golden set."""
    items = yaml.safe_load(goldenset_path.read_text(encoding="utf-8"))["items"]
    law_items = [
        item
        for item in items
        if any(source.get("type") == "law" for source in item["expected_sources"])
    ]

    hits = 0.0
    rr = 0.0
    ndcg = 0.0
    scored = 0

    for item in law_items:
        results = search_laws(
            session,
            item["question_ar"],
            embedder=embedder if mode in ("dense", "hybrid") else None,
            mode=mode,
            limit=limit,
        )
        relevances = [
            _relevant(result.law_name, result.article_number, item["expected_sources"])
            for result in results
        ]
        hits += hit_at_k(relevances, limit)
        rr += reciprocal_rank(relevances)
        ndcg += ndcg_at_k(relevances, limit)
        scored += 1

    if scored == 0:
        return RetrievalScores(0.0, 0.0, 0.0, 0)
    return RetrievalScores(
        hit_at_10=hits / scored,
        mrr=rr / scored,
        ndcg_at_10=ndcg / scored,
        items=scored,
    )
