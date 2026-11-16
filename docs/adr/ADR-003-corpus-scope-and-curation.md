# ADR-003: Commercial-law corpus scope and curation

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

The knowledge base is read-only and lives outside the repository. It is built by
`knowledge-base/tools/build_kb.py` and is not in git. It holds 49 laws as 5,067 article chunks
(`laws/commercial_laws.jsonl`) and a pilot of 5,000 commercial-court judgment PDFs from
1443-1444 AH, drawn with seed 485 from 20,732 available cases. The full judgment set (91,786
kept files, 3.32 GB) stays on disk.

The data is dirty in specific, verified ways: PDFs extract as Arabic presentation forms; every
paragraph's lines are printed bottom-to-top; date digits come out reversed; filename years are
unreliable; the same case appears in several files; and the law store's `article_number` field
keeps only the first word of a compound ordinal. The original store also lacked two laws that
commercial lawyers need. The team are not lawyers.

## Decision

**Scope.** The law corpus is the 49-law store plus two laws fetched from laws.boe.gov.sa
(ADR-010): 5,194 rows in `law_articles`. The judgment corpus is the 5,000-PDF pilot. Sources are
never edited.

**Laws** (`src/naib/ingest/laws.py`). Each chunk is normalized; the article number is parsed
from the article heading into an integer (`src/naib/ingest/ordinals.py`), not taken from the
truncated source field; law names are resolved through a curated alias table
(`data/law_aliases.yaml`); a content hash makes re-ingestion idempotent. Superseded laws are
kept and marked `superseded`.

**Judgments** (`src/naib/ingest/judgments.py`), in this order:

1. Rebuild the reading order (ADR-009).
2. Curate: keep only documents whose legal field is commercial and that name a commercial court
   or circuit. Everything else is rejected with a reason code in `ingest_rejections`.
3. Identity: the case number comes from the title printed inside the PDF; the Hijri year comes
   from the header field السنة, or from the title when the header gives a Gregorian year. The
   filename is never used.
4. Pseudonymize names and remove direct identifiers (ADR-009).
5. Section into `summary`, `facts`, `reasons`, `ruling`: by explicit headings when present, by
   wording markers otherwise. `judgments.section_source` records which.
6. Classify the outcome from the ruling wording by explicit rules; otherwise `unknown`.
7. Deduplicate by `(case_number, year_ah)`, keeping the more complete copy, and by
   normalized-text hash.
8. Store the full section text (`judgment_texts`), chunks of at most 230 words that are exact
   substrings with offsets (`judgment_sections`), and citation edges (`citations_graph`).

A file that cannot be read, curated or sectioned is rejected and counted, never loaded with
empty text. Ingestion is idempotent. The counts are in `docs/ingestion-report.md`.

## Alternatives

- **Ingest all 91,786 kept files.** More precedents for UC-2. Rejected for this release: hours
  of extraction and embedding, and the pilot is enough to answer the research question. The
  pipeline takes `--source full` when the team decides to scale.
- **Ingest only a short list of core laws.** Smaller index and fewer contested look-alikes.
  Rejected: procedure and supporting laws carry the deadlines, and contested items in the
  golden set exist precisely because similar periods live in different laws.
- **Reuse the earlier Naib 560-law store.** Larger coverage for free. Rejected: other legal
  domains are out of scope and would add wrong-domain hits.
- **Fix the source chunker.** Cleaner input. Rejected: the knowledge base is read-only; parsing
  the heading at ingestion recovers the full ordinal without touching the source.
- **Use an LLM to section judgments and classify outcomes.** Better on unusual wording.
  Rejected: non-deterministic, costs tokens for every file, and cannot be explained line by
  line. The price of rules is the `unknown` outcome and the `fallback` section source.

## Consequences

- Judgment coverage is 1443-1444 AH only; the evaluation must not claim other years.
- The executive regulation of the Commercial Courts Law is missing (ADR-010); questions that
  need it should get "not found", and the golden set has such an item (GS-032).
- Outcome and section labels are rule-based and can be wrong; they are shown as metadata, and
  no claim reaches the lawyer on their strength alone, because every claim needs a verified
  quote.
- The derived store can be rebuilt from the read-only input at any time.
- Legal correctness of the corpus reading is not certified by the team (`docs/goldenset-review.md`).

## References

- `src/naib/ingest/laws.py`, `src/naib/ingest/judgments.py`, `src/naib/ingest/sections.py`,
  `src/naib/ingest/ordinals.py`
- `knowledge-base/README.md`, `knowledge-base/manifests/stats.json`
- `docs/ingestion-report.md`, `docs/p4-extraction-report.md`
- ADR-009, ADR-010
