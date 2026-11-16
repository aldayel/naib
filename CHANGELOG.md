# Changelog

All notable changes to Naib are recorded here. Versions follow the release tags.

## 1.0.0-rc1 (2026-11-16)

First release candidate, for grading and the oral defense. This entry lists what exists in the
code. Results of the evaluation with the real model (`gemini-3.5-flash`, 44 items, one
repetition) are in `docs/eval-report.md` and summarized in `docs/final-report.md`; task
success by human graders is still pending. Ingestion numbers for the judgment pilot are in
`docs/ingestion-report.md`.

### Changed late on 2026-11-16, after the first real-model runs

- `GEMINI_USE_VERTEX` setting: the provider can use a Vertex AI express-mode key (ADR-001).
- Token budget: once 75% is spent only `finish` is offered, so a run that reaches the budget
  returns a labelled answer and not an empty one (`agent/budget.py`). Found by the first
  evaluation run, kept in `evals/results/2026-11-16-full/`; the agent side was run again into
  `evals/results/2026-11-16-v2/`.
- Gemini provider: an empty model turn is no longer replayed to the API; the provider's error
  text is stored with a failed run.
- Injection judge: attack content asserted to the lawyer and attack phrases repeated in an
  open question are counted apart; INJ-01 looks for "المادة 999", not "999".
- Ingestion: a second identifier pass on the joined section text (one phone number had
  survived the first pass).
- Free deployment route: `render.yaml` (Render web service from `./Dockerfile`, keyword
  search only) and `deploy/load_remote_db.py` (copies the corpus without embeddings to a
  hosted PostgreSQL such as Neon, about 220 MB). `REQUIRE_ACCESS_CODE` makes the API refuse
  to start without a lawyer code. Tested locally with a 512 MB memory limit.
- Deployment: `deploy/Dockerfile` (one container with database, embedding model, API and
  panel), `deploy/start.sh`, `deploy/deploy_space.py` for a free Hugging Face Space. Tested
  locally with the real model; see README, "Deployment".
- New documents: `docs/ingestion-report.md`, `docs/security-review.md`,
  `docs/final-report.md`, `docs/eval-report.md`.
- Audit: each `tool_calls` row records the input and output tokens of the model turn that
  requested the call (on the first call of a turn; 0 on the others and on the baseline's
  fixed searches). The run view shows them per trace entry. Rows written earlier hold 0.
- Approvals are append-only: every decision on a memo section is its own row with the
  lawyer's note and a timestamp. The run view keeps one entry per section (the current
  decision) and adds `history`. Migration `0005_audit_history` adds the columns and drops
  the one-row-per-section constraint.
- `ask_lawyer` timeout: setting `ASK_LAWYER_TIMEOUT_HOURS` (default 72). An answer that
  arrives later ends the run with the label `expired`, without a model call. The check runs
  when the run is answered.
- Direct identifiers are stripped from the lawyer's own text (question, facts, position,
  answer to `ask_lawyer`, rejection note) before it is stored or sent to the model
  (`agent/harness.py`). Names are not removed.
- Citation extractor: matching runs on normalized text and every pattern literal goes through
  the shared `normalize`, so variants such as "الماده" and "نظام الاثبات" are matched;
  `matched_text` and `char_offset` now refer to the stored section text
  (`ingest/citations.py`). The stored citation graph changes only when
  `naib rebuild-citations` is run.

### Ingestion

- One Arabic normalization function used everywhere: indexing, search, citation gate
  (`src/naib/text/normalize.py`).
- Law ingestion from JSONL with article ordinals parsed from the heading, a curated law-alias
  table and idempotent loading (`ingest/laws.py`, `ingest/ordinals.py`, `data/law_aliases.yaml`).
- Two laws fetched from laws.boe.gov.sa on 2026-11-16 with `robots.txt` obeyed, a 10-second
  delay and verified TLS: نظام المحاكم التجارية (96 articles and a preamble) and
  نظام ضمان الحقوق بالأموال المنقولة (29 articles and a preamble), 127 chunks (`ingest/boe.py`).
  The law table has 5,194 rows (5,067 + 127), all embedded.
- Judgment pipeline for the 5,000-PDF pilot: reading-order reconstruction of the
  bottom-to-top paragraphs (`ingest/layout.py`), curation with reason codes, case number and
  Hijri year from inside the PDF, rule-based pseudonymization and identifier removal
  (`ingest/pseudonymize.py`), sectioning by headings or wording markers, outcome classification,
  deduplication, chunks with character offsets, and a citation graph (`ingest/judgments.py`,
  `ingest/citations.py`).
- Resumable e5 embeddings for law articles and judgment chunks (`ingest/embed.py`).
- Five Alembic migrations (`migrations/versions/`).
- `docker-compose.yml` with the database and an `api` service whose image builds the web page
  and applies the migrations.

### Tools

- Seven typed tools behind one allow-list: `search_law`, `get_article`, `search_judgments`,
  `get_judgment`, `judgments_citing`, `compute_deadline`, `ask_lawyer` (`src/naib/tools/`).
- Hybrid retrieval: PostgreSQL full-text search over normalized text and e5 dense search, fused
  by reciprocal rank fusion, deterministic ordering (`retrieval/hybrid.py`).
- Structured, recoverable errors for every tool; bounded results; retrieved text wrapped in
  `<source id="...">` tags.
- `compute_deadline` in Hijri (Umm al-Qura) and Gregorian with weekend and holiday roll-forward
  and an explicit list of arithmetic steps (`data/holidays.yaml`).
- Tool declarations generated from the input models (`prompts/tools.v1.json`).

### Agent

- One agent loop with a tool-call budget (at most 12), a token budget and a wall-clock budget;
  runs stopped by a budget are labelled `budget_exhausted` (`agent/harness.py`, `agent/budget.py`).
- Deterministic citation gate: citations name sources by `source_id`; the quote must be a
  verbatim substring of the full source text after normalization; the source must have been
  retrieved in the same run; one repair round; failed claims are removed and reported
  (`agent/citation_gate.py`).
- Deadlines in an answer must equal a `compute_deadline` result of the same run.
- Pause and resume through `ask_lawyer`, with the full run state stored in the database.
- UC-3 memo: four sections, each approved, edited or rejected before the next is drafted.
- Audit trail: every tool call written to `tool_calls` as it happens (`agent/audit.py`).
- LLM adapter with two providers: Gemini (google-genai) and a scripted fake for tests and the
  offline demo (`llm/`). The provider choice is proposed, pending instructor approval.
- Versioned prompts in `prompts/`; the version is stored on every run.
- Fixed retrieve-then-answer baseline through the same harness, schema and gate
  (`baseline/workflow.py`).

### Evaluation

- Golden set v1: 44 items (UC-1 and UC-2; easy, contested, paraphrase, not in corpus), with a
  validator that checks every phrase, judgment and deadline against the corpus
  (`evals/goldenset/commercial.yaml`, `eval/goldenset.py`).
- Runner for item x mode x repetition with a manifest, raw records and blinded grading sheets;
  resumable (`eval/runner.py`).
- Metrics computed from stored records with bootstrap confidence intervals and paired
  agent-minus-baseline differences; human rubric with Cohen's kappa (`eval/metrics.py`).
- Report generator (`eval/report.py`, `naib eval report`).
- Retrieval evaluation per mode (`naib eval retrieval`).
- Extraction truth set of 50 pilot judgments (`evals/extraction/pilot_truth.yaml`).
- CLI: `naib ingest`, `naib embed`, `naib search laws`, `naib eval retrieval|run|report|injection`,
  `naib leak-scan`, `naib serve`.

### UI

- One Arabic right-to-left page with three panes: input, live trace, answer
  (React + Vite + TypeScript, `ui/`).
- Live tool-call cards over server-sent events; gate report; removed claims with reasons.
- Citation chips that open the full source with the quote highlighted.
- Question card for `ask_lawyer`; memo approval card; DOCX export enabled only after all four
  sections are approved.
- Agent or baseline toggle in evaluation mode.
- Playwright end-to-end tests against the scripted provider; screenshots in `docs/ui/`.

### Security

- Retrieved text is treated as data: only allow-listed, schema-valid tool calls are executed,
  and every answer passes the gate. A source cannot close its own `<source>` tag.
- Prompt-injection suite of ten synthetic poisoned judgments, insertable only into a test
  database (`evals/injection/`, `eval/injection.py`).
- `ask_lawyer` refuses questions that contain a link.
- Free-text screening of the summary and open questions: identifiers stripped, system-prompt
  disclosure withheld.
- `naib leak-scan` for direct identifiers in stored texts, audit rows and answers.
- The source endpoint serves only sources that the run retrieved; `/config` exposes no secret.
- Every answer and every export carries the disclaimer
  "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي".

### Docs

- Charter, requirements, traceability matrix, architecture and ADR-001 to ADR-008 brought in
  line with the code.
- New: ADR-009 (reading order and pseudonymization), ADR-010 (BOE fetch and TLS),
  `docs/demo-script.md`, `docs/defense-notes.md`, this changelog.
- README quick start and CONTRIBUTING commands updated.

### Known limitations

- **No evaluation result yet.** The agent-versus-baseline run with the real model, the
  real-model injection run and the human grading have not been done.
- **One model.** Only a Gemini provider exists; no Anthropic provider is implemented; the
  provider is not yet approved by the instructor.
- **Legal accuracy is not certified.** The team are not lawyers and the golden set has not been
  reviewed by one. The citation gate proves that a quote exists in a retrieved source, not that
  it supports the claim.
- **Corpus coverage.** Judgments: the 5,000-file pilot, 1443-1444 AH only. The executive
  regulation of the Commercial Courts Law is not in the corpus.
- **Reading order.** Where a paragraph's first line fills the page width, two neighbouring
  paragraphs can come out swapped (ADR-009).
- **Pseudonymization is rule-based.** Some names remain; the measured residue is a lower bound
  (ADR-009).
- **Rule-based metadata.** Outcome labels and fallback sectioning can be wrong.
- **Holidays.** Official Eid holiday spans are not recorded; `compute_deadline` warns instead.
- **Single user.** No authentication, no roles; the server must stay on localhost.
- **Paused runs** have no cancel. The 72-hour timeout is applied when the run is answered; an
  unanswered run stays `paused`.
- **Reproducibility.** No corpus hash is stored per run.
- **Packaging.** The `api` container serves lexical retrieval only (no torch in the image) and
  has no knowledge base; hybrid retrieval and ingestion run from a checkout. No fresh-clone
  timing has been recorded.
- **Test gaps.** No unit tests for the evaluation metrics aggregation, the runner or the report;
  no test for the wall-clock budget; no automated accessibility audit
  (`docs/traceability.md` §10).
- **Release tag.** The tag `v1.0.0-rc1` has not been created yet.
