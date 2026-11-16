# ADR-007: Hybrid retrieval and a citation graph

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

Arabic legal queries mix exact terms (law names, article numbers, terms of art) with paraphrase
and colloquial wording. A lexical index misses a paraphrase that shares few words with the
article; a dense index can miss an exact number or a rare term. PostgreSQL has no Arabic
stemmer. Judgments cite articles explicitly, so a link from article to judgment can be extracted
at ingestion and used as a third way to find precedents.

## Decision

**Hybrid retrieval** (`src/naib/retrieval/hybrid.py`), one code path for law articles and for
judgment chunks:

- **Lexical.** PostgreSQL full-text search with the `simple` configuration over text normalized
  by the project's one normalization function. The query is normalized the same way, split into
  terms of two or more characters, stripped of a fixed list of function words, and joined with
  OR. Ranking is `ts_rank_cd`.
- **Dense.** `intfloat/multilingual-e5-large`, 1024 dimensions, with the `query: ` and
  `passage: ` prefixes, cosine distance, HNSW index.
- **Fusion.** Reciprocal rank fusion with k = 60 over the top 50 candidates of each side. No
  score calibration is needed because only ranks are used.
- **Filters** are applied inside both queries: law name, tier and status for laws; court, Hijri
  year range and section for judgments.
- **Determinism.** Every ordering has a tie-breaker on the primary key.
- **Judgment results** keep at most one chunk per (judgment, section), so one long judgment
  cannot fill the list.
- **Modes.** `hybrid`, `lexical` or `dense`. When no embedder is loaded (`EMBED_DEVICE=none`)
  the tools run in lexical mode.

**Chunks.** A law article is one chunk. A judgment section is cut into chunks of at most 230
words that are exact substrings of the section text, with character offsets, so a quote can be
located and highlighted.

**Citation graph** (`src/naib/ingest/citations.py`, table `citations_graph`). A citation is
kept only when an article number (digits, a dual form, or an Arabic ordinal) is tied to a law
name from a known list (`src/naib/ingest/law_names.py`) in the same sentence, and the name
resolves through the alias table. Contract clauses such as "المادة 7 من العقد" are ignored.
Edges are extracted from the `reasons` and `ruling` sections only. `judgments_citing` reads the
graph and returns the passage around each citation.

The graph is a discovery aid, not proof. A claim built on a `judgments_citing` result still
needs a verified quote from the returned passage.

## Alternatives

- **Lexical only.** No GPU, no model download. Rejected as the default: it fails on the
  paraphrase items. It remains available as a mode and is what tests and CI use.
- **Dense only.** Simpler query. Rejected: it can miss exact article numbers and rare terms and
  gives no deterministic handle on a law name.
- **Arabic stemming or a custom text-search dictionary.** Better lexical recall. Rejected for
  now: it needs a server extension or a dictionary build inside the database image;
  normalization handles orthographic variants and the dense side covers morphology.
- **A cross-encoder reranker.** Usually improves the top of the list. Rejected for now: extra
  latency and GPU memory on every tool call, and no measurement yet that shows the need.
- **LLM-based citation extraction.** Would catch free-form citations. Rejected:
  non-deterministic and costly over thousands of files; the rules are auditable and tested.
- **A graph database.** Natural for traversals. Rejected: the only query is "judgments citing
  this article", which one indexed table answers.

## Consequences

- Two indexes must be kept consistent; an embedding run is needed after every ingestion.
- The lexical side does not stem: a query word matches only its exact normalized form.
- The citation graph misses citations to laws outside the known list and citations to the
  executive regulation that is not in the corpus; its measured coverage is in
  `docs/ingestion-report.md`.
- k = 60, the candidate depth of 50 and the chunk size are fixed constants, not tuned on the
  golden set.
- Retrieval quality on the golden set per mode is measured by `naib eval retrieval`; the
  numbers are in `docs/ingestion-report.md`.

## References

- `src/naib/retrieval/hybrid.py`, `src/naib/ingest/embed.py`, `src/naib/ingest/citations.py`
- `src/naib/tools/search_law.py`, `search_judgments.py`, `judgments_citing.py`
- `tests/unit/test_hybrid.py`, `tests/unit/test_citations.py`, `tests/integration/test_tools_db.py`
- `docs/requirements.md` FR-014 to FR-018, NFR-014
