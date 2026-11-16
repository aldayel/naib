import pytest

from naib.retrieval.hybrid import rrf_fuse


@pytest.mark.unit
def test_rrf_prefers_documents_in_both_rankings() -> None:
    fused = rrf_fuse([["a", "b"], ["b", "c"]])

    assert [chunk_id for chunk_id, _ in fused] == ["b", "a", "c"]
    assert fused[0][1] == pytest.approx(1 / 62 + 1 / 61)


@pytest.mark.unit
def test_rrf_handles_empty_rankings() -> None:
    assert rrf_fuse([]) == []
    assert rrf_fuse([[], []]) == []


@pytest.mark.unit
def test_rrf_k_changes_the_score_scale_not_the_order() -> None:
    default = rrf_fuse([["a"], ["b"]])
    larger = rrf_fuse([["a"], ["b"]], k=1000)

    assert [chunk_id for chunk_id, _ in default] == ["a", "b"]
    assert [chunk_id for chunk_id, _ in larger] == ["a", "b"]
    assert larger[0][1] < default[0][1]


@pytest.mark.unit
def test_query_terms_strip_the_article_and_stopwords() -> None:
    from naib.retrieval.hybrid import query_terms

    assert query_terms("ما هي المحكمة المختصة بالنظر في الشيكات؟") == [
        "محكمه",
        "مختصه",
        "نظر",
        "شيكات",
    ]
    assert query_terms("للشركة والشركة الشركة") == ["شركه"]
    assert query_terms("في من على") == []


@pytest.mark.unit
def test_query_and_index_use_the_same_prefix_rule() -> None:
    from naib.retrieval.hybrid import ARTICLE_PREFIX_RE
    from naib.store.models import LEXICAL_TSV

    prefixes = ARTICLE_PREFIX_RE.pattern.split("(")[1].split(")")[0]

    assert f"({prefixes})" in LEXICAL_TSV


@pytest.mark.unit
def test_short_words_keep_their_article_letters() -> None:
    from naib.retrieval.hybrid import query_terms

    # "الى" is not the article + one letter; a two-letter remainder is required to strip.
    assert query_terms("البيع") == ["بيع"]
    assert query_terms("الم") == ["الم"]
