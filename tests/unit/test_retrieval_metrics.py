import math

import pytest

from naib.eval.retrieval import hit_at_k, ndcg_at_k, reciprocal_rank


@pytest.mark.unit
def test_hit_at_k() -> None:
    assert hit_at_k([False, True], 10) == 1
    assert hit_at_k([False, False], 10) == 0
    assert hit_at_k([], 10) == 0


@pytest.mark.unit
def test_reciprocal_rank() -> None:
    assert reciprocal_rank([True, False]) == 1.0
    assert reciprocal_rank([False, True]) == 0.5
    assert reciprocal_rank([False, False]) == 0.0


@pytest.mark.unit
def test_ndcg_at_k() -> None:
    assert ndcg_at_k([True, False]) == pytest.approx(1.0)
    assert ndcg_at_k([False, True]) == pytest.approx(1 / math.log2(3))
    assert ndcg_at_k([False, False]) == 0.0
