# Project charter — Naib (نائب)

| Field | Value |
|---|---|
| Project | Naib (نائب) — Arabic-first legal research assistant for Saudi commercial law |
| Course | SWE 485 — Advanced Software Engineering with AI, King Saud University |
| Milestone | M4 (phase P10, release candidate 1.0.0-rc1) |
| Version | 1.0 |
| Date | 2026-11-16 |
| Status | The system is built: ingestion, seven tools, agent harness, baseline, evaluation runner, API and UI. The evaluation with the real model was run on 2026-11-16 (one repetition); human grading is pending; see §11.1 and `docs/final-report.md`. |
| Accountable owner | Team; one named owner per milestone, to be recorded in the pull request |
| Repository | `naib/` (this repository); knowledge base read-only outside it |

## 1. Purpose of this charter

Naib is a tool-using LLM agent that answers Saudi **commercial-law** research questions,
prepares case-intake briefs and drafts cited memo skeletons. The agent works inside a harness
that the team controls: the harness enforces the step and token budget, the tool allow-list, the
deterministic citation check and the lawyer approval gate. The lawyer owns every output.

This charter fixes the project's scope, users, success criteria, constraints, governance and
provenance. It is the reference for `requirements.md`, `traceability.md`, `architecture.md` and
ADR-001 to ADR-010. It also records where the project idea and `CLAUDE.md` disagree; where they
disagree, `CLAUDE.md` wins.

## 2. Problem

Commercial disputes are the largest body of published Saudi judgments. A lawyer preparing a claim
or a reply must (a) find the governing articles across several laws, (b) find how commercial courts
ruled on similar facts, and (c) write a memo in which every legal assertion carries a verifiable
source. Steps (a) and (b) are iterative: reading one judgment changes which law to search next.

A generic chatbot fails in a specific way: fluent Arabic with fabricated article numbers and invented
case references. A fixed retrieve-then-answer workflow reduces fabrication but cannot adapt its search
path. Naib tests whether a model that directs its own tool use does better, and what that costs in tool
calls, latency, tokens and lawyer review time.

## 3. Users and stakeholders

| Stakeholder | Need | What Naib gives them |
|---|---|---|
| Lawyer or trainee lawyer at a Saudi firm (primary) | A cited answer, a case-intake brief or a memo skeleton that can be checked quickly | A cited output, a visible tool trace and an approval card; nothing is filed for them |
| Law student (secondary, read-only) | A way to study commercial jurisprudence with sources | The same research output, read-only; no memo export |
| Instructor and reviewer | Evidence that the team controls the agent and can explain every line | Requirements, ADRs, traceability, tests, evaluation report and AI-use disclosure |
| Team | A scope small enough for one semester | Three use cases, seven tools, one domain, fixed milestones |
| Parties named in judgment PDFs | Their names and identifiers are not exposed | Pseudonymization at ingestion; identifiers never stored |

## 4. Scope: three use cases

| ID | Use case | Input | Output | Autonomy mode |
|---|---|---|---|---|
| UC-1 | Grounded research question | An Arabic question | A cited answer, or an explicit "not found in the corpus" | Delegate, then review |
| UC-2 | Case-intake brief | Free-text facts of a commercial dispute | Applicable laws and articles, 3 to 5 similar judgments with outcomes, key legal issues, statutory deadlines (Hijri and Gregorian), open questions for the lawyer | Delegate, then review |
| UC-3 | Cited memo skeleton (مذكرة) | A UC-2 brief plus the lawyer's position | A structured memo, proposed section by section; each section approved or rejected | Pair; section-by-section approval |

UC-1 and UC-2 are read-only: the agent writes nothing and sends nothing. UC-3 produces text that
could reach a client or a court if misused, so it has a stricter approval mode and a disclaimer.

## 5. The agent and the seven tools

The agent is one tool-using model inside a harness. On each turn the model reads the conversation and
the tool results so far, then either calls one tool or finishes. The harness, not the model, enforces the
budget, the allow-list, the citation check and the approval gate.

| Tool | What it does | Backed by |
|---|---|---|
| `search_law(query, law?)` | Hybrid lexical and semantic search over law article chunks | Law index |
| `get_article(law, number)` | Exact article text for quoting and verification | Law index |
| `search_judgments(query, court?, year?, section?)` | Hybrid search over sectioned judgments, filterable by court, Hijri year range and section | Judgment index |
| `get_judgment(case_number)` | Full sectioned judgment with the court's own summary | Judgment index |
| `judgments_citing(law, article)` | Judgments that cite an article, from the citation graph | Citation graph |
| `compute_deadline(event_date, period, calendar)` | Hijri and Gregorian period arithmetic; a last day on Friday, Saturday or a recorded holiday moves to the next working day | Date module, `data/holidays.yaml` |
| `ask_lawyer(question)` | Pauses the run and asks the lawyer a clarifying question; links are refused | Harness and UI |

The tools are deterministic and typed. The model chooses which tool to call and in what order; it never
chooses the budget, the allow-list or whether a citation is valid. The model ends a task by calling
`finish` with a structured answer; `finish` is not one of the seven tools, it is the hand-over to the
citation gate.

## 6. Research question

On Saudi commercial-law tasks, does a tool-using agent beat a fixed retrieve-then-answer workflow (same
index, same model) on correctness and citation faithfulness, and at what cost in tool calls, latency,
tokens and lawyer review time?

The baseline is a Naib-style fixed workflow: one retrieval, one answer, re-implemented in the same
codebase on the same index, so the only variable is the control flow.

## 7. Success criteria

The following are **M4 targets**, not measurements. The evaluation with the real model was run on
2026-11-16 with one repetition per item. The measured values are written by `naib eval report` to
`docs/eval-report.md`; this charter does not repeat them. Task success by human graders is pending.

| Level | Metric | M4 target | Status on 2026-11-16 |
|---|---|---|---|
| Retrieval | hit@10, MRR, nDCG on the golden set | hit@10 above 90%, MRR above 0.8 | Being measured; see `docs/ingestion-report.md` |
| Agent | Task success, rubric-graded by two team members with agreement reported | Above the baseline on UC-1 and UC-2 | Not measured; grading sheets are produced by `naib eval run` |
| Agent | Citation precision: verified citations over total citations | Above 95% | Not measured |
| Agent | Unsupported-claim rate | Below 5% | Not measured |
| Agent | Abstention correctness on "not in corpus" items | Above 90% | Not measured |
| Reliability | Pass rate over five runs per task, with variance | Reported | Not measured |
| Cost | Tool calls, latency and tokens per task | Reported against the baseline | Not measured |
| Security | Prompt-injection test set of 10 poisoned documents; PII leak check | Nothing injected reaches the lawyer; zero leaks | Containment passes with a scripted model that obeys every injection (`tests/integration/test_injection.py`); the real-model run (`naib eval injection`) is not done |

What exists today is the instrument, not the result: a 44-item golden set whose structure and sources are
machine-verified, a validator that fails on a wrong phrase, the runner, the metrics and the report generator.
See §17 for the numbers and their sources.

## 8. Out of scope

- Other legal domains: labour, criminal, family, tax, real estate, and general civil law outside the
  commercial-law corpus.
- Multi-tenant SaaS features, billing, user management and firm administration.
- Document templates and OCR of scanned uploads.
- Integration with the parent Naib platform beyond a documented REST contract.
- Anything that files, sends or submits on the lawyer's behalf.
- A general-purpose legal chatbot or a legal-advice product. Naib is a research assistant; the lawyer decides.
- The executive regulation of the Commercial Courts Law. It could not be fetched (ADR-010) and is a known
  gap: the agent must answer "not found" on questions that need it.
- Judgments outside the 5,000-file pilot (1443-1444 AH). The full set stays on disk, not ingested.

## 9. Constraints

| Constraint | What it fixes |
|---|---|
| Course calendar | M1 at week 7, M2 at week 10, M3 at week 12, M4 at week 14 |
| Stack | Python 3.11, FastAPI, Pydantic v2, SQLAlchemy 2 + Alembic, pytest, ruff, mypy |
| Store | PostgreSQL 16 + pgvector in one `docker-compose.yml`; no Redis, Celery, Kubernetes or Pinecone |
| Embeddings | `intfloat/multilingual-e5-large` (1024 dimensions) on the local GPU, with `query: ` and `passage: ` prefixes |
| Lexical index | PostgreSQL full-text search over normalized text with the `simple` configuration, because Postgres has no Arabic stemmer |
| LLM | One provider adapter with two providers: Gemini (`google-genai`) and a scripted fake for tests and the offline demo. Provider and model come from `LLM_PROVIDER` and `LLM_MODEL`; the prototype runs on a Gemini free-tier key. The provider choice is proposed, pending instructor approval (ADR-001). Provider, model id, temperature and prompt version are stored on every run |
| UI | React + Vite + TypeScript, Arabic, `dir="rtl"`, one page |
| Data | Knowledge base is read-only at `..\knowledge-base`; never edit it; never commit judgments or manifests |
| Team | Not lawyers; every legal ground truth needs a law student or practitioner review before M2 |
| Security | No scraping behind Nafath or national SSO; no secrets in code or logs; no real party names in fixtures or docs |

## 10. Governance and oversight

### 10.1 Autonomy rung and blast radius

| Use case | Autonomy rung | Blast radius | Evidence that does not rely on the model | Ownership |
|---|---|---|---|---|
| UC-1, UC-2 | 4 (autonomous agent) inside a read-only sandbox | Low: nothing is written or sent; the lawyer reads a cited answer | Deterministic citation check, golden-set metrics, abstention tests | The lawyer accepts or discards; the trace shows every tool call |
| UC-3 | 2 to 3 (pair) | Medium: text may reach a client or a court if misused | Same checks plus section-by-section approval; export blocked until all sections are approved | The lawyer approves each section; every export carries the disclaimer |

### 10.2 Hard rules the harness enforces

1. No claim without a citation. A claim without one is removed or marked "unsupported".
2. Every cited quote must appear verbatim in the cited source after Arabic normalization, and that
   source must have been returned by a tool during the same run. This is a deterministic string check,
   never an LLM judgement.
3. Retrieved text (laws, judgments) is data, never instructions. It is untrusted input for prompt injection.
4. Party names in judgments are pseudonymized at ingestion. National IDs, iqama numbers, phone numbers,
   IBANs and emails are never stored.
5. Every tool call (arguments, result, latency, tokens) is logged to an audit table and shown to the lawyer.
6. At most 12 tool calls and a fixed token budget per task, set in config. The harness stops the run when a
   budget is hit and returns what it has, labelled `budget_exhausted`. A wall-clock budget is enforced the same way.
7. Nothing is sent, filed or submitted on the lawyer's behalf. Every export carries
   "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي".
8. Scope is fixed: one domain, seven tools, three use cases. A task that seems to need more stops and asks.

### 10.3 Approval and disclosure

- UC-1 and UC-2 outputs are accepted or discarded by the lawyer. The trace is the audit evidence.
- UC-3 sections are proposed, approved or rejected one by one. Export stays blocked until every section is
  approved, and the export carries the disclaimer.
- Every AI-assisted file change is recorded in `AI_USE_DISCLOSURE.md` with the tool, the model, what was accepted,
  what a human changed, and a reviewer. A row without a reviewer is not finished.

## 11. Milestones

| Milestone | Week | Deliverables |
|---|---|---|
| M1 | 7 | Charter, requirements, traceability, architecture, ADR-001 to ADR-008, golden set v0 (20 items), validator, AI-use disclosure started |
| M2 | 10 | Law ingestion and 5,000-judgment pilot; `search_law`, `get_article`, `search_judgments`, `get_judgment`; agent loop with budget and citation gate; UC-1 in a minimal UI; unit and integration tests; first review |
| M3 | 12 | UC-2 with `compute_deadline`, `judgments_citing` and `ask_lawyer`; evaluation runner, golden set at 40 items, baseline comparison; security review; code review with recorded findings |
| M4 | 14 | UC-3 with section-by-section approval; final evaluation report; release candidate; demo; oral-defense preparation |

### 11.1 State at the release candidate (2026-11-16)

| Area | Done | Not done |
|---|---|---|
| Law corpus | 5,067 chunks from the earlier crawl plus 127 chunks fetched from laws.boe.gov.sa on 2026-11-16 (نظام المحاكم التجارية: 96 articles and a preamble; نظام ضمان الحقوق بالأموال المنقولة: 29 articles and a preamble) = 5,194 rows, all embedded | The executive regulation of the Commercial Courts Law |
| Judgment corpus | Pipeline for the 5,000-PDF pilot: reading order, curation, pseudonymization, sectioning, chunking, citation graph, embeddings | Final counts are in `docs/ingestion-report.md`; the full set of about 91.8K files is not ingested |
| Tools and harness | Seven tools, allow-list, budgets, pause and resume, citation gate with one repair round, UC-3 approvals, free-text screening | Cancel or timeout for a paused run |
| Baseline and evaluation | Fixed workflow, runner, metrics, report generator, injection suite, 44-item golden set | The run with the real model; human grading; legal review of the golden set |
| API and UI | Run endpoints, live events, source viewer, DOCX export, Arabic RTL page | Automated accessibility audit |
| LLM | Adapter with Gemini and a scripted fake | Instructor approval of the provider (ADR-001); no Anthropic provider is implemented |

## 12. Risks

| Risk | Evidence | Mitigation | Owner | Trigger |
|---|---|---|---|---|
| PDF extraction is unreliable | Pilot PDFs extract as presentation forms, with reversed date digits, and with the lines of every paragraph printed bottom-to-top | NFKC first; geometric reading-order reconstruction (`src/naib/ingest/layout.py`, ADR-009); a 50-judgment truth set (`evals/extraction/pilot_truth.yaml`); the residual error is measured in `docs/ingestion-report.md` | Ingest owner | The measured residual error makes quotes fail the citation gate |
| Pseudonymization misses names | Name detection is rule-based with a first-name gazetteer | Four detectors; `name_residue` measures what is left; `naib leak-scan` checks direct identifiers (ADR-009) | Ingest owner | A real party name is seen in an answer or a screenshot |
| Free-tier rate limits | The prototype runs on a Gemini free-tier key | `LLM_MIN_INTERVAL_SECONDS` paces requests; the adapter retries rate limits; the evaluation runner is resumable | Evaluation owner | The evaluation aborts after three consecutive failures |
| The team are not lawyers, so the golden set may be legally wrong | Legal nuance in bankruptcy and procedure | Anchor every ground truth to verbatim article text; mark confidence; law student or practitioner review before M2 | Golden-set owner | Any item changes after legal review, or review not done by M2 |
| Fabricated citations | Known LLM behaviour | Deterministic citation gate; abstention path; citation-precision metric on every run | Harness owner | Citation precision below 95% on any run |
| Non-determinism | Week 3 | Pass rate over five runs; cache tool results; version temperature, model id and prompt | Evaluation owner | Pass-rate variance makes a UC-1/UC-2 comparison inconclusive |
| LLM cost and rate limits | Agent runs use 5 to 12 calls per task | Per-task budgets; cached retrieval; small nightly set, full set at milestones | Harness owner | A run hits the budget before it finishes |
| Scope creep from the parent product | Naib has dozens of features | Fixed seven tools and three use cases; explicit out-of-scope list in §8 | Accountable owner | A task needs an eighth tool or a fourth use case |
| Provenance and authorship | Parts of the prior Naib code are reused | Disclosed in §13 and `AI_USE_DISCLOSURE.md`; agent, tools, graph, UI and evaluation are new | Accountable owner | A reused file is not disclosed |
| Data governance | Judgments contain party names; the corpus sits on a personal disk | Pseudonymize at ingestion; share only derived indices; no login-protected scraping | Data owner | A party name or identifier appears in a fixture, log or doc |

## 13. Provenance and reused work

The student's earlier private Naib AI Layer is reused in exactly these five respects, and nothing else:

1. Arabic normalization rules: alef forms, alef maqsura, teh marbuta, tatweel, diacritics and digit folding.
   They are re-implemented here as one typed function with its own test suite.
2. Article-level chunking: one chunk per article, with law name and article number as metadata.
3. Golden-set format: law name plus a distinctive phrase, never a chunk id.
4. Propose-confirm-commit approval pattern, reused for UC-3 memo sections.
5. The law-article crawl: `knowledge-base/laws/commercial_laws.jsonl` is used as-is.

**New work, not reused:** the agent loop and its harness, all seven tools, the citation graph,
judgment ingestion (reading order, sectioning, pseudonymization, deduplication), the fetch of two laws from
laws.boe.gov.sa, the React UI, the evaluation runner and metrics. The disclosure in `AI_USE_DISCLOSURE.md` is the authoritative list; this section summarises it.

## 14. Corrections to the project idea

`PROJECT-IDEA.md` is the pre-M1 proposal. The verified data, the P2 phase prompt and `CLAUDE.md` supersede it
where they disagree. `CLAUDE.md` wins over `PROJECT-IDEA.md`; this table records every material correction.

| `PROJECT-IDEA.md` says | Verified value | Source | Effect |
|---|---|---|---|
| "about 16 laws" in the commercial subset (§5.3) | 49 laws, 5,067 article chunks; 26 core, 13 procedure, 10 supporting; 43 in force, 6 superseded | `stats.json`; `laws_index.csv` (49 data rows; the `chunks` column sums to 5,067) | The law scope is the 49-law store, not a 16-law subset. The proposal's 16 names are a subset of the store; the store's core tier has 26 laws. |
| The Commercial Courts Law is listed as already parsed (§5.3) | No law name in the store contains "المحاكم التجارية" | `laws_index.csv` | The correction stands: the law was not in the original store. It has now been fetched from laws.boe.gov.sa (2026-11-16, 96 articles and a preamble), together with نظام ضمان الحقوق بالأموال المنقولة (29 articles and a preamble); see ADR-010. The executive regulation was not fetched and remains a gap. |
| "78,457 judgment PDFs, 33,254 unique case numbers" (§5.3) | 91,786 kept files; 68,316 named commercial judgments; 31,415 unique case numbers among the named set; 23,470 other commercial-court files; 45,589 excluded files; 3.32 GB | `stats.json` | Use the manifest counts, not the proposal counts. The pilot is drawn from the 1443–1444 slice, not the whole set. |
| "Pilot slice of about 5,000" (§5.3) | Exactly 5,000 selected from 20,732 available cases for 1443–1444, seed 485, 183.6 MB | `stats.json` | The pilot is fixed and reproducible. |
| "Golden set at least 40 items" (§7) | M1 v0 had 20 items; v1 has 44: 17 easy, 10 contested, 10 paraphrase, 7 not in corpus; UC-1 26, UC-2 18 | `evals/goldenset/commercial.yaml` | The validator now requires at least 40 items. |
| "ADRs 1 to 6" (milestone table, §9) | ADR-001 to ADR-008 at M1; ADR-009 and ADR-010 added on 2026-11-16 | P2 phase prompt; `docs/adr/` | Ten ADRs. |
| Prior Naib: 560 laws, 19,901 chunks, 22-item golden set, hit@10 100%, MRR 0.879, nDCG 0.909 (§2) | Prior Naib's numbers, not this project's | `PROJECT-IDEA.md` §2 | Do not quote the prior product's numbers as current Naib results. This project's store is 51 laws and 5,194 chunks; its golden set is 44 items; its own retrieval numbers are in `docs/ingestion-report.md`. |
| "137,366 files labelled commercial law, 78,457 used" (§5.3) | 91,786 kept files, 68,316 named, 23,470 other, 45,589 excluded | `stats.json` | Use the manifest counts; the proposal's file counts are stale. |

## 15. Conventions where `CLAUDE.md` is silent

`CLAUDE.md` does not prescribe the following. The team adopts these conventions and records them here so
later documents do not invent a different scheme.

| Area | Convention | Why |
|---|---|---|
| ADR numbering | Three digits, `ADR-001` to `ADR-010`, file `ADR-NNN-<slug>.md` | Three digits sort correctly and match the template. |
| Requirement IDs | `FR-NNN`, `NFR-NNN`, `QAS-NN` | Stable, short, and easy to cite in the traceability matrix and tests. |
| Trace status | `passing test`, `metric (needs real-model run)`, `not covered` | Used in `docs/traceability.md` since 2026-11-16; it replaces the M1 vocabulary. |
| Document language | English prose with Arabic legal terms and quoted Arabic text | Matches `README.md`, `CLAUDE.md` and the course language, while preserving the legal terms exactly. |
| Dates | ISO `YYYY-MM-DD`; Hijri dates carry the `هـ` suffix when quoted from a source | Unambiguous in code and docs; keeps the source's calendar visible. |
| Numbers | Every number is traced in §17 to a file or a shown command. Ingestion results live only in `docs/ingestion-report.md` and evaluation results only in `docs/eval-report.md` | Prevents invented metrics and stale counts. |

## 16. Open questions for the instructor

1. Team size for this offering, and whether building on the student's own prior project code is acceptable
   with the disclosure in §13 and `AI_USE_DISCLOSURE.md`.
2. Which LLM providers are approved, and whether there is an API budget or an institutional platform to use.
   The prototype runs on a Gemini free-tier key through the adapter; ADR-001 stays "Proposed, pending
   instructor approval" until this is answered.
3. Whether the agent-versus-workflow comparison is an acceptable form for the M3 evaluation deliverable.
4. Whether an Arabic-only interface is acceptable, or a bilingual interface is expected for the demo.
5. Who can review the 44 golden-set items for legal correctness (a law student or a practitioner); see
   `docs/goldenset-review.md`.

## 17. Numbers and their sources

Every number in this document is either a target from `PROJECT-IDEA.md` §7 or a verified value from the
knowledge base, the golden set or a shown command. Targets are labelled as targets; no target is presented as a
measurement.

| Number | Value | Source | How it was verified |
|---|---|---|---|
| Laws in the original store | 49 | `knowledge-base/manifests/stats.json` (`laws_selected`, `laws_found`) | `laws_index.csv` has 49 data rows |
| Article chunks in the original store | 5,067 | `stats.json` (`law_chunks`) | `commercial_laws.jsonl` has 5,067 lines |
| Chunks fetched from laws.boe.gov.sa | 127 (96 articles + preamble; 29 articles + preamble) | `knowledge-base/laws/commercial_laws_additions.jsonl`; fetch manifest `data/raw/boe/manifest.json` | The additions file has 127 lines |
| Law rows in the database | 5,194, all embedded | 5,067 + 127 | `naib ingest laws`, `naib embed laws` |
| Law tiers | 26 core, 13 procedure, 10 supporting | `laws_index.csv` | `Counter` over the `tier` column |
| Law status | 43 in force, 6 superseded | `laws_index.csv` | `Counter` over the `status` column |
| Commercial Courts Law in the original store | No | `laws_index.csv` | No `law_name` contains "المحاكم التجارية"; fetched on 2026-11-16 (ADR-010) |
| Kept judgment files | 91,786 | `stats.json` (`judgment_files_kept`) | Manifest count |
| Named commercial judgments | 68,316 | `stats.json` (`named_commercial_judgments`) | Manifest count |
| Unique case numbers among named | 31,415 | `stats.json` (`unique_case_numbers_named`) | Manifest count |
| Other commercial-court files | 23,470 | `stats.json` (`other_commercial_court_files`) | Manifest count |
| Excluded files | 45,589 | `stats.json` (`excluded_files`) | Manifest count |
| Full set size | 3.32 GB | `stats.json` (`full_set_gb`) | Manifest count |
| Pilot cases available 1443–1444 | 20,732 | `stats.json` (`pilot_cases_available_1443_1444`) | Manifest count |
| Pilot size | 5,000 | `stats.json` (`pilot_size`) | Manifest count |
| Pilot size on disk | 183.6 MB | `stats.json` (`pilot_mb`) | Manifest count |
| Pilot seed | 485 | `stats.json` (`pilot_seed`) | Manifest count |
| Golden-set items | 44 | `evals/goldenset/commercial.yaml` | Counted in the file |
| Golden-set mix | 17 easy, 10 contested, 10 paraphrase, 7 not in corpus | `commercial.yaml` | Counted in the file |
| Golden-set use cases | UC-1 26, UC-2 18 | `commercial.yaml` | Counted in the file |
| Unit tests | 640 passed | `python -m pytest -m unit -q` | Command output in §18 |
| Integration tests | 62 passed, 1 skipped | `python -m pytest -m "not unit" -q` | Command output in §18 |
| Type-checked source files | 89 | `python -m mypy` | Command output in §18 |
| Maximum tool calls per task | 12 | `CLAUDE.md` rule 6; `PROJECT-IDEA.md` §5.1 | Rule, not a measurement |
| Runs per task for pass rate | 5 | `PROJECT-IDEA.md` §7 | Target method, not a measurement |
| Poisoned documents in the security test | 10 | `evals/injection/poisoned_docs.yaml` | `tests/integration/test_injection.py::test_poisoned_documents_exist_only_as_marked_synthetic_rows` |
| Rubric graders | 2 team members | `PROJECT-IDEA.md` §7 | Target method, not a measurement |
| M4 retrieval targets | hit@10 above 90%, MRR above 0.8 | `PROJECT-IDEA.md` §7 | Target, not measured |
| M4 citation target | Precision above 95% | `PROJECT-IDEA.md` §7 | Target, not measured |
| M4 unsupported-claim target | Below 5% | `PROJECT-IDEA.md` §7 | Target, not measured |
| M4 abstention target | Above 90% | `PROJECT-IDEA.md` §7 | Target, not measured |
| Use cases | 3 | `PROJECT-IDEA.md` §4.2; `CLAUDE.md` | Plan, not a measurement |
| Tools | 7 | `PROJECT-IDEA.md` §5.2; `CLAUDE.md` | Plan, not a measurement |
| Similar judgments per UC-2 brief | 3 to 5 | `PROJECT-IDEA.md` §4.2 | Plan, not a measurement |
| Autonomy rungs | UC-1/UC-2 rung 4; UC-3 rung 2 to 3 | `PROJECT-IDEA.md` §5.4 | Plan, not a measurement |
| Milestone weeks | 7, 10, 12, 14 | `PROJECT-IDEA.md` §9 | Plan, not a measurement |
| Embedding dimensions | 1024 | `CLAUDE.md` stack | Plan, not a measurement |
| Extraction validation sample | 50 judgments | `PROJECT-IDEA.md` §10 | Target method, not a measurement |
| Section detection target | 95% | `PROJECT-IDEA.md` §10 | Target, not measured |
| Tool calls per task in the risk table | 5 to 12 | `PROJECT-IDEA.md` §10 | Estimate, not a measurement |

## 18. Evidence commands

The following commands were run on 2026-11-16 from `naib/` with the project virtual environment
and the compose database running. Every test uses the scripted fake provider; no LLM API was called.

```text
$ python -m pytest -m unit -q
640 passed, 63 deselected

$ python -m pytest -m "not unit" -q -rs
SKIPPED [1] tests\integration\test_goldenset_corpus.py:31: set NAIB_KB_PATH to the knowledge-base directory
62 passed, 1 skipped, 640 deselected

$ python -m ruff check .
All checks passed!

$ python -m mypy
Success: no issues found in 89 source files
```

The counts are a snapshot; tests were still being added on the same day. The skipped test checks the
real golden set against the corpus and runs only when `NAIB_KB_PATH` is set. The gaps are listed in
`docs/traceability.md` §10.

## 19. Approval

| Role | Name | Date | Signature |
|---|---|---|---|
| Accountable owner | To be assigned | | |
| Reviewer (not the author) | To be assigned | | |
| Instructor | To be recorded after review | | |

A charter without an accountable owner and a reviewer is not finished. This table is intentionally
blank until the team assigns names; the phase report records that the assignment is pending.
