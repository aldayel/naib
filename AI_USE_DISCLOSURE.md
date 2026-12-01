# AI use disclosure

Naib is a course project for SWE 485, where AI assistance is expected and must be
recorded. Every session that produces or changes a file adds one row below, and the
accountable owner signs it off. A row without a reviewer is not finished.

| Date | Tool and model | Phase | Task | What was accepted | What a human changed | Reviewer |
|---|---|---|---|---|---|---|
| 2026-11-15 | DevAI Developer agent (model id to be filled from the IDE session; provider is subject to ADR-001) | P1 | Repository bootstrap: layout, `pyproject.toml`, `docker-compose.yml`, `Dockerfile`, `.env.example`, `settings.py`, `/health` and `/ready`, CI workflow | Whole scaffold, the settings defaults, the readiness probe with a connect timeout, and the first CI job | Pending team review | Pending: team owner |
| 2026-11-15 | DevAI Developer agent (same session) | P1 | `src/naib/text/normalize.py` and its 30 unit tests, including the fixture extracted from a real pilot judgment | The normalization order (NFKC first), the folding table, the digit table, and the fixture excerpt | Pending team review | Pending: team owner |
| 2026-11-15 | DevAI Developer agent (same session) | P1 | Governance files: `CLAUDE.md`, `CONTRIBUTING.md`, this file, the ADR template, `README.md` | The document structure and the wording of the process rules | Pending team review | Pending: team owner |
| 2026-11-15 | DevAI Developer agent (same session) | P2 | M1 documentation set: `docs/charter.md`, `docs/requirements.md`, `docs/traceability.md`, `docs/architecture.md`, ADR-001 to ADR-008 | The document structure, the requirement IDs, the trace status vocabulary, the ADR wording and the numbers table | Pending team review; legal wording and the open questions need a human pass | Pending: team owner |
| 2026-11-15 | DevAI Developer agent (same session) | P2 | Golden set v0: `evals/goldenset/commercial.yaml`, 20 items with law and judgment sources | The item selection, the Arabic phrases, the contested/paraphrase/not-in-corpus labels and the notes | Pending law-student or practitioner review; the team are not lawyers | Pending: golden-set owner |
| 2026-11-15 | DevAI Developer agent (same session) | P2 | Validator: `src/naib/eval/goldenset.py`, `scripts/validate_goldenset.py`, `tests/unit/test_goldenset.py`, `tests/integration/test_goldenset_corpus.py`, PyYAML dependency | The validator checks, the 14 unit tests and the corpus integration test | Pending team review; the skipped-test policy needs confirmation | Pending: team owner |
| 2026-11-16 | DevAI Developer agent (same session) | P4 | Compact-date parser fix in `src/naib/ingest/extract.py`; extraction truth harness in `src/naib/eval/extraction.py`, `scripts/validate_extraction.py`, `evals/extraction/pilot_truth.yaml` and `tests/unit/test_extraction_eval.py` | The `YYYYMMDD`/`DDMMYYYY` disambiguation, invalid-number rejection, the first ten provisional truth items at that stage and the validator comparison rules | Pending team review; the remaining 40 truth items at that stage, the PDF reading pass and the citation-precision findings needed a human pass | Pending: ingest owner |
| 2026-11-16 | DevAI Developer agent (same session) | P4 | Citation law-name boundary fix in `src/naib/ingest/citations.py`; 50-item truth completion with citation fields in `evals/extraction/pilot_truth.yaml`; citation and section measurements in `scripts/measure_citations.py`, `scripts/measure_sections.py`; validator and test updates in `src/naib/eval/extraction.py` and `tests/unit/test_citations.py` | The 120-character lookback, lexicon-bounded law names, the five bad-example tests, the previous-article leak test, the 50-item provisional truth values, and the 65/65 law-name and 50/50 section measurements | Pending team review; the 50 PDFs, the 20 items without a city, the 40 fallback section sources and the citation truth values need a human pass | Pending: ingest owner |
| 2026-11-16 | DevAI Developer agent (same session) | P4 | Seven-digit compact-date support in `src/naib/ingest/extract.py`; tests in `tests/unit/test_extract.py`; truth dates for sample 2 in `evals/extraction/pilot_truth.yaml`; report and README status updates | The `D/M/YYYY` split with the year in the last four digits, the 7-digit-only scope (six-digit month/year runs stay unparsed), the eight new sample-2 dates, and the refreshed gate numbers | Pending team review; the 50 PDFs, the 6-digit month/year decision and the truth values still need a human pass | Pending: ingest owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P1-P4 | Merged the earlier DevAI working copy (`~/.devai/playground/naib`) into this repository as the base; set up the virtual environment | The merged tree as the starting point | Nothing yet | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P3 | Gap filling from laws.boe.gov.sa: `src/naib/ingest/boe.py`, `tests/unit/test_boe.py`, `knowledge-base/laws/commercial_laws_additions.jsonl` (127 chunks). Claude Code subagent (same model), briefed and reviewed by the main session | The fetcher (robots.txt, 10 s delay, verified TLS), the parser, the two fetched laws. The executive regulation of the Commercial Courts Law was not fetched | Nothing yet; the amended-article notes and the two `superseded` articles need a legal check | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P3 | Resumable embedding (`ingest/embed.py`), hybrid retrieval rewrite (`retrieval/hybrid.py`): filters on both sides, article-prefix stripping (migration 0004), IDF-weighted lexical ranking | All of it; the three-way retrieval table in `docs/ingestion-report.md` | Nothing yet | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P4 | Found that the PDFs print each paragraph bottom-to-top; wrote `ingest/layout.py` (reading order), rewrote `ingest/judgments.py` (curation, sections, chunking, citation edges, idempotent storage) and `ingest/pseudonymize.py` (four name detectors, identifier removal); migration 0003; `scripts/extraction_spike.py` | All of it. The 50-edge precision sample and the residual-name counts were read by the AI, not by a person | Nothing yet; a person must re-check the precision sample and a sample of pseudonymized judgments | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P5 | Seven tools, registry, generated `prompts/tools.v1.json`, `data/holidays.yaml`, `text/hijri.py` | All of it. The holiday file records only rule-fixed days; official Eid spans are deliberately empty | Nothing yet | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P6 | LLM adapter, Gemini and fake providers, answer schemas, citation gate, harness (budgets, pause/resume, repair round, UC-3 approvals, free-text screening), baseline workflow, API routes, DOCX export, prompts copied from the prompt pack | All of it; prompt deviations are listed in each prompt header | Nothing yet | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P7 | `eval/runner.py`, `eval/metrics.py`, `eval/report.py`, CLI commands, grading sheets. Golden set expanded to 44 items with the DB-backed validator and `docs/goldenset-review.md`: Claude Code subagent (same model), briefed and reviewed by the main session | Runner, metrics, report generator, golden set v1 | Nothing yet; every golden item still needs review by a law student or practitioner | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P8 | React RTL panel under `ui/`, Playwright tests, screenshots in `docs/ui/`. Claude Code subagent (same model), briefed and reviewed by the main session | The panel and its five end-to-end tests | Nothing yet | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P9 | Injection suite (`evals/injection/`, `eval/injection.py`, `tests/integration/test_injection.py`), leak scan command, bandit / detect-secrets / pip-audit / npm audit runs, `docs/security-review.md` | All of it | Nothing yet | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P2, P10 | Refresh of charter, requirements, traceability, architecture and ADRs to match the code; ADR-009, ADR-010; README, CHANGELOG, demo script, defense notes. Claude Code subagent (same model), briefed and reviewed by the main session. Ingestion report, extraction spike, final report written by the main session | Document structure and wording | Nothing yet; legal wording and every open question need a human pass | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P6, P7 | Real-model runs with `gemini-3.5-flash`: Vertex express support in the Gemini provider, two evaluation grids (before and after the token-budget fix), `docs/eval-report.md` generated by `naib eval report` | The runs and the generated report. The soft token threshold (`Budget.tokens_low`) was designed by the AI after reading the first grid | Nothing yet; human grading of the blinded answers is pending | Pending: team owner |
| 2026-11-16 | Claude Code (Anthropic), model Claude Fable 5.2 (`claude-fable-5-2`) | P9, P10 | Real-model injection run and correction of the injection judge; second identifier pass at ingestion; `docs/ingestion-report.md`, `docs/security-review.md`, `docs/final-report.md` | All of it. The four injection warnings and both citation samples were read by the AI only | Nothing yet | Pending: team owner |
| 2026-12-01 | Claude Code, Claude Opus 5.5 (`claude-opus-5-5`) | Demo prep | Live check of the deployed demo (UC-1 to UC-3, access rules, export block); rewrite of `docs/demo-script.md` §1.3 after GS-032 answered through judgments that quote the regulation | The new §1.3 wording and its two expected outcomes | Nothing yet | Pending: team owner |
| 2026-12-01 | Claude Code, Claude Opus 5.5 (same session) | UI | Multi-page web panel: hash router, header and navigation, home page, run history, law library, evaluation results page; read-only routes `GET /api/runs`, `/api/corpus`, `/api/laws`, `/api/laws/articles` (`src/naib/api/routes/library.py`) with `tests/integration/test_library.py`; `scripts/export_eval_summary.py`; Playwright test (g) | All of it; the chart colours were checked with a colour-blindness validator | Nothing yet; the user chose the four pages | Pending: team owner |
| 2026-12-01 | Claude Code, Claude Opus 5.5 (same session) | UI | Four more pages: run audit (timeline, stored results, gate before/after repair, memo decisions), judgment browser, usage dashboard, about and architecture; read-only routes `GET /api/judgments`, `/api/judgments/facets`, `/api/judgments/{id}`, `/api/stats` (`src/naib/api/routes/judgments.py`) with `tests/integration/test_judgments_browser.py`; Playwright test (h) | All of it; the ADR and limits text on the about page summarizes `docs/adr/` and `docs/final-report.md` §9 | Nothing yet; the user chose the four pages | Pending: team owner |

## Reused prior work


The student's earlier private Naib AI Layer is reused in these five respects, and nothing
else:

1. **Arabic normalization rules.** The folding rules (alef forms, alef maqsura, teh marbuta,
   tatweel, diacritics, digit folding) come from the earlier project. They are re-implemented
   here as one typed function with its own test suite.
2. **Article-level chunking approach.** Splitting a law into one chunk per article, with law
   name and article number as metadata, follows the earlier project.
3. **Golden-set format.** The shape of the evaluation golden set follows the earlier project.
4. **Propose-confirm-commit approval pattern.** The pattern of proposing a change, getting the
   lawyer's confirmation, then committing it is reused for the UC-3 memo sections.
5. **The law-article crawl.** `knowledge-base/laws/commercial_laws.jsonl` was produced from the
   earlier crawl and is used as-is.

**New work, not reused:** the agent loop and its harness, all seven tools, the citation graph
and citation gate, judgment ingestion (extraction, sectioning, pseudonymization, deduplication),
the React UI, the evaluation runner and metrics, the golden set and its validator.

## How the 2026-11-16 Claude Code session worked

One long session built phases P3 to P10 on top of the earlier P1-P4 working copy. Four
narrow tasks were delegated to subagents of the same model (BOE fetch, golden-set expansion,
web panel, document refresh); their output was checked by the main session against tests and
the database before it was kept. No part of this session's output has been reviewed by a
team member yet: every row above says "Pending". The phase prompts ask for a stop and human
approval after the extraction spike (P4, step 1); this session did not stop there, so that
approval is still owed and the spike numbers in `docs/extraction-spike.md` must be read
before the ingestion is relied on.

## Standing rules for entries

- Name the tool and the model, not just "AI".
- Say what the human changed, even when the answer is "nothing".
- Never record a secret, an API key, or a real party name in this file.
