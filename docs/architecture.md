# Architecture

| Field | Value |
|---|---|
| Version | 1.0 (release candidate) |
| Date | 2026-11-16 |
| Status | Describes the code as built. Paths are relative to `src/naib/` unless they start with another top-level folder. |
| Source | The code, `docs/requirements.md`, `CLAUDE.md` |
| ADRs | ADR-001 to ADR-010 in `docs/adr/` |

## 1. Scope and constraints

Naib is one tool-using LLM agent for Saudi commercial law, seven deterministic tools, a harness
that controls the agent, a PostgreSQL store, an ingestion pipeline, an evaluation package and a
React page. It is a single-user, local system: one PostgreSQL 16 database with pgvector from
`docker-compose.yml`, one Python process for the API, harness and tools, and a local embedding
model. There is no Redis, Celery, Kubernetes or hosted vector store (ADR-006).

This document states no measured result. Ingestion numbers are in `docs/ingestion-report.md`;
evaluation numbers are in `docs/eval-report.md`.

## 2. C4 level 1: system context

```mermaid
flowchart LR
  lawyer["Lawyer or trainee lawyer"]
  student["Law student"]
  reviewer["Reviewer or instructor"]
  naib["Naib: research agent, harness, tools, store, UI"]
  llm["LLM provider: Google Gemini API"]
  boe["laws.boe.gov.sa: official law texts"]
  kb["Knowledge base on disk: law JSONL, judgment PDFs, read-only"]

  lawyer -->|"question, facts, position, approvals"| naib
  student -->|"question"| naib
  naib -->|"cited answer, trace, DOCX memo"| lawyer
  naib -->|"prompt, tool declarations, tool results"| llm
  llm -->|"tool calls, structured answer"| naib
  boe -->|"two law pages, fetched once"| naib
  kb -->|"ingestion input"| naib
  reviewer -->|"reads traces and reports"| naib
```

The LLM provider is the only external service used at run time. With `LLM_PROVIDER=fake` the
system runs with no external service at all. Naib sends nothing to any other party.

## 3. C4 level 2: containers

```mermaid
flowchart TB
  user["Lawyer browser"]
  subgraph process["One Python process: naib serve"]
    ui["Web UI: React, built to ui/dist, served as static files"]
    api["API: FastAPI, api/main.py and api/routes/runs.py"]
    bus["Event bus: api/events.py, in memory"]
    harness["Agent harness: agent/harness.py"]
    gate["Citation gate: agent/citation_gate.py"]
    tools["Seven tools: tools/"]
    retrieval["Hybrid retrieval: retrieval/hybrid.py"]
    adapter["LLM adapter: llm/adapter.py"]
    embedder["Query embedder: multilingual-e5-large, optional"]
  end
  cli["CLI: naib ingest, embed, eval, leak-scan"]
  db[("PostgreSQL 16 + pgvector")]
  gemini["Gemini API"]
  fake["Fake provider: scripted, offline"]
  files["Knowledge base files"]

  user -->|"HTTPS on localhost"| ui
  ui -->|"JSON and server-sent events"| api
  api --> harness
  api --> bus
  harness --> bus
  harness --> adapter
  harness --> tools
  harness --> gate
  gate -->|"full source text"| db
  tools --> retrieval
  retrieval --> embedder
  retrieval -->|"SQL: tsvector and vector"| db
  harness -->|"runs, tool_calls, approvals"| db
  adapter --> gemini
  adapter --> fake
  cli --> files
  cli --> db
  cli --> harness
```

| Container | Responsibility | Code | Technology |
|---|---|---|---|
| Web UI | Input pane, live trace, answer with citation chips, source viewer, question card, memo approval and export | `ui/src/` | React, Vite, TypeScript, plain CSS |
| API | Request validation, run lifecycle, live events, source text, DOCX export | `api/main.py`, `api/routes/runs.py`, `api/export.py`, `api/events.py` | FastAPI, Pydantic v2, python-docx |
| Harness | The loop, the budgets, pause and resume, the repair round, memo approvals, free-text screening | `agent/harness.py`, `agent/budget.py`, `agent/runtime.py`, `agent/prompts.py` | Python |
| Citation gate | Deterministic check of every citation and every deadline | `agent/citation_gate.py` | Python, no LLM |
| Tools | Seven typed tools behind one allow-list | `tools/*.py`, `tools/registry.py`, `tools/base.py` | Python, Pydantic input models |
| Retrieval | Lexical and dense ranking fused by reciprocal rank fusion | `retrieval/hybrid.py` | PostgreSQL full-text search, pgvector |
| LLM adapter | One interface, two providers | `llm/adapter.py`, `llm/providers/gemini.py`, `llm/providers/fake.py` | google-genai |
| Store | Laws, judgments, citation graph, runs, audit, approvals, rejections | `store/models.py`, `migrations/versions/` | SQLAlchemy 2, Alembic |
| Ingestion | Laws from JSONL; two laws from laws.boe.gov.sa; judgments from PDFs; embeddings | `ingest/` | PyMuPDF, sentence-transformers |
| Baseline | Fixed retrieve-then-answer workflow through the same harness | `baseline/workflow.py` | Python |
| Evaluation | Golden-set validator, runner, metrics, report, injection suite | `eval/`, `evals/` | Python, YAML |

## 4. The agent loop

### 4.1 Sequence

```mermaid
sequenceDiagram
  actor L as Lawyer
  participant UI as Web UI
  participant API as API
  participant H as Harness
  participant M as LLM adapter
  participant T as Tools
  participant G as Citation gate
  participant DB as PostgreSQL

  L->>UI: question or facts
  UI->>API: POST /api/runs with wait false
  API->>H: start(use_case, input)
  H->>DB: insert run, status running
  API-->>UI: 202 with the run id
  UI->>API: GET /api/runs/id/events
  loop until finish, pause or budget
    H->>H: check token and wall-clock budget
    H->>M: complete(messages, finish plus tools)
    M-->>H: tool calls and token usage
    alt a tool call
      H->>T: execute(name, arguments)
      Note over T: allow-list check, then argument validation
      T->>DB: search or lookup
      DB-->>T: rows
      T-->>H: payload in source tags, source references
      H->>DB: insert tool_calls row, commit
      H-->>UI: event tool_call
    else ask_lawyer
      H->>DB: save state, status paused
      H-->>UI: event paused with the question
      L->>UI: answer
      UI->>API: POST /api/runs/id/answer
      API->>H: resume(run, answer)
      Note over H: the answer becomes the tool result and the loop continues
    else finish
      H->>G: verify_claims(claims, sources of this run, deadlines)
      G->>DB: read the full text of each cited source
      G-->>H: verified claims, unsupported claims, report
      H-->>UI: event gate
      opt claims failed and the repair round is unused
        H->>M: tool result citations_failed with the failed claims
        M-->>H: tool calls or a second finish
        H->>G: verify again, last time
      end
      H->>H: screen summary and open questions
      H->>DB: save result and gate report
    end
  end
  alt UC-1 or UC-2
    H-->>UI: event completed
    UI->>API: GET /api/runs/id
    API-->>UI: answer, trace, gate report, disclaimer
  else UC-3
    H-->>UI: event awaiting_approval
    L->>UI: approve, edit or reject the section
    UI->>API: POST /api/runs/id/approval
    API->>H: decide(run, section, decision)
    H->>DB: upsert approvals row
    Note over H: approved or edited moves to the next section, rejected redrafts
    L->>UI: export after four approved sections
    UI->>API: GET /api/runs/id/export
    API-->>UI: DOCX with the disclaimer, or 409
  end
```

### 4.2 Rules the loop enforces (`agent/harness.py`)

| Rule | Where | Detail |
|---|---|---|
| Allow-list | `tools/registry.py::execute` | A name outside the seven returns `unknown_tool`; it is logged and counts against the budget |
| Argument validation | `tools/registry.py::execute` | The tool's Pydantic input model; failure returns `invalid_arguments` |
| Tool-call budget | `_advance`, `_run_calls` | At most `TOOL_CALL_BUDGET` (never above 12). When it is used up, the next model turn is offered `finish` only; other calls get `tool_budget_exhausted` |
| Token and wall-clock budget | `agent/budget.py::Budget.exhausted` | Checked before every model call; the run ends with label `budget_exhausted` and `stop_reason` `token_budget` or `wall_clock_budget` |
| Text-only turn | `_advance` | Nudged at most `MAX_NUDGES` (2) times, then the run ends with `stop_reason: "no_finish"` |
| Malformed `finish` | `_finish` | The validation problems are returned at most `MAX_FINISH_ERRORS` (2) times, then the run ends with label `invalid_final_answer` |
| Citation gate | `_finish` | Every `finish` goes through the gate; nothing else produces an answer |
| One repair round | `_finish` | `state["repair_used"]`; the template is `prompts/citation_repair.v1.md` |
| All claims failed | `_finish` | The answer becomes `not_found` with label `all_claims_unverified` |
| Free-text screening | `_screen_free_text` | Identifiers stripped; a summary or question containing a marker line of the system prompt is withheld (`prompt_disclosure`) |
| Pause | `_run_calls`, `resume` | `ask_lawyer` returns `pause=True`; the state, the pending question and the unexecuted calls of the same turn are saved |
| Provider failure | `_advance` | Status `failed`; only the error class name is stored |

### 4.3 Run states

```mermaid
stateDiagram-v2
  [*] --> running: POST /api/runs
  running --> paused: ask_lawyer
  paused --> running: POST answer
  running --> completed: UC-1 or UC-2 finish accepted or budget hit
  running --> awaiting_approval: UC-3 memo section drafted
  awaiting_approval --> running: decision then next section or redraft
  awaiting_approval --> completed: fourth section approved
  running --> failed: provider error
  completed --> [*]
  failed --> [*]
```

A budget stop is not a separate status: the run is `completed` and the answer carries
`label: "budget_exhausted"`.

### 4.4 The citation gate (`agent/citation_gate.py`)

For each citation, in this order:

1. The `source_id` must be a key of the sources this run retrieved
   (`source_not_retrieved_in_this_task`).
2. The quote, after `clean_quote` and `normalize`, must have at least 15 characters
   (`quote_too_short`).
3. `normalize(quote)` must be a substring of `normalize(full source text)`; the full text is
   read from `law_articles.text` or `judgment_texts.text` by `agent/audit.py::fetch_source_text`
   (`quote_not_found_in_source`).

A claim passes when at least one of its citations passes; its failing citations are dropped. A
claim with no citation fails with `no_citation`, except UC-2 claims in section `facts`, which
restate the lawyer's own text. A deadline is kept only when both of its dates equal one
`compute_deadline` result stored during the run. The gate fails closed and never calls a model.
`locate` maps a match back to character offsets of the original text so the UI can highlight
it; it has no part in the pass or fail decision.

### 4.5 Prompts

Prompts are versioned files in `prompts/`, loaded by `agent/prompts.py`; the version (`v1`) is
stored on every run.

| File | Use |
|---|---|
| `agent_system.v1.md` | System prompt; placeholders `{TOOL_CALL_BUDGET}`, `{USE_CASE_INSTRUCTIONS}` |
| `use_cases.v1.md` | One block per use case, inserted into the system prompt |
| `citation_repair.v1.md` | The single repair message; `{FAILED_CLAIMS}` is filled by the gate |
| `baseline.v1.md` | The baseline's one prompt; same evidence sentence as the agent |
| `tools.v1.json` | Generated by `scripts/generate_tool_schemas.py` from the tool input models; a unit test fails when it is stale |

## 5. Data model (`store/models.py`)

```mermaid
erDiagram
  judgments ||--o{ judgment_texts : "has one per section"
  judgments ||--o{ judgment_sections : "has chunks"
  judgments ||--o{ citations_graph : "cites"
  runs ||--o{ tool_calls : "logs"
  runs ||--o{ approvals : "records"

  law_articles {
    bigint id PK
    string chunk_id UK
    text law_name
    text law_name_norm
    int article_number
    text article_label
    string tier
    string status
    text text
    text text_norm
    tsvector tsv
    vector embedding
    string content_sha256
  }
  judgments {
    bigint id PK
    text case_number
    string year_ah
    text court
    text city
    text circuit
    string instance
    string outcome
    string section_source
    text source_file
    string text_sha256 UK
  }
  judgment_texts {
    bigint id PK
    bigint judgment_id FK
    string section
    text text
  }
  judgment_sections {
    bigint id PK
    bigint judgment_id FK
    string section
    int chunk_index
    text text
    text text_norm
    int char_start
    int char_end
    tsvector tsv
    vector embedding
  }
  citations_graph {
    bigint id PK
    bigint judgment_id FK
    text law_name
    text law_name_norm
    int article_number
    text matched_text
    int char_offset
    string section
  }
  runs {
    string id PK
    string use_case
    string mode
    string status
    jsonb input
    jsonb state
    jsonb result
    jsonb gate_report
    string provider
    string model
    float temperature
    string prompt_version
    int tokens_in
    int tokens_out
    int llm_calls
    int latency_ms
  }
  tool_calls {
    bigint id PK
    string run_id FK
    int seq
    string tool
    jsonb args
    jsonb result
    string result_sha256
    int result_size
    int result_count
    string error
    int latency_ms
  }
  approvals {
    bigint id PK
    string run_id FK
    string section_key
    string decision
    text edited_text
  }
  ingest_rejections {
    bigint id PK
    text source_file UK
    string reason_code
    text detail
  }
```

| Table | One row is | Notes |
|---|---|---|
| `law_articles` | One article chunk of a law or regulation | `article_number` is an integer parsed from the article heading (`ingest/ordinals.py`); `status` is `in_force` or `superseded`; `tsv` is a generated column `to_tsvector('simple', text_norm)`; `embedding` is `vector(1024)`. Also stores `law_aliases`, `chapter`, `source_url` |
| `judgments` | One case per `(case_number, year_ah)` | Unique on `(case_number, year_ah)` and on `text_sha256`; `instance` is `first_instance` or `appeal`; `outcome` is one of `accepted`, `rejected`, `partial`, `dismissed_jurisdiction`, `other`, `unknown`; `section_source` is `explicit` or `fallback` |
| `judgment_texts` | The full pseudonymized text of one section of one judgment | Sections `summary`, `facts`, `reasons`, `ruling`. This is the text the citation gate checks quotes against |
| `judgment_sections` | One retrieval chunk of a section | At most 230 words with a short overlap; `char_start` and `char_end` index into the `judgment_texts` row |
| `citations_graph` | One resolved statutory citation in a judgment | Extracted from the `reasons` and `ruling` sections; `char_offset` locates the citing passage |
| `runs` | One agent or baseline run | `mode` is `agent` or `baseline`; `state` holds the conversation, the retrieved sources, the computed deadlines and counters, so a paused run can continue; `result` is the verified answer or the memo |
| `tool_calls` | One executed or rejected tool call | Unique on `(run_id, seq)`; written and committed as the call happens |
| `approvals` | The latest decision on one memo section | Unique on `(run_id, section_key)`; `decision` is `approved`, `edited` or `rejected` |
| `ingest_rejections` | One rejected judgment file | Reason codes: `empty_text`, `no_legal_field`, `non_commercial_field`, `non_commercial_court`, `missing_case_or_year`, `no_sections`, `unreadable_pdf` |

Indexes: GIN on both `tsv` columns; HNSW with `vector_cosine_ops` on both `embedding` columns;
B-tree on `(law_name_norm, article_number)`, `(status, tier)`, `(year_ah, outcome)`,
`citations_graph (law_name_norm, article_number)` and the foreign keys.

Migrations: `0001_law_store.py` (pgvector extension, `law_articles`), `0002_judgment_store.py`
(`judgments`, `judgment_sections`, `citations_graph`, `ingest_rejections`),
`0003_runs_and_texts.py` (`judgment_texts`, `runs`, `tool_calls`, `approvals`,
`judgments.section_source`).

Two things the M1 design had and the code does not: tokens per tool call (tokens are stored
per run, because only LLM calls spend tokens) and a corpus hash per run.

## 6. Ingestion pipeline

```mermaid
flowchart TB
  subgraph laws["Laws: naib ingest laws, naib embed laws"]
    l0["commercial_laws.jsonl: earlier crawl"]
    b0["laws.boe.gov.sa: two law pages"]
    b1["ingest/boe.py: robots.txt, 10 s delay, verified TLS, raw HTML and manifest"]
    b2["parse_law_page: one record per article, verbatim text"]
    b3["commercial_laws_additions.jsonl"]
    l1["ingest/laws.py: normalize, parse article ordinal, resolve law aliases, content hash"]
    l2[("law_articles")]
    l3["ingest/embed.py: e5 passage embeddings"]
    b0 --> b1 --> b2 --> b3 --> l1
    l0 --> l1 --> l2 --> l3 --> l2
  end
  subgraph judg["Judgments: naib ingest judgments, naib embed judgments"]
    j0["Pilot PDFs"]
    j1["layout.extract_visual_lines: lines with position, NFKC, mirrored parentheses, glued digits"]
    j2["layout.split_document: title, header, summary, body"]
    j3["layout.logical_paragraphs: READING ORDER, group lines into paragraphs and reverse each group"]
    j4["judgments.curate and case_and_year: commercial field and court, year from the header"]
    j5["pseudonymize_paragraphs: names to placeholders, identifiers removed"]
    j6["split_sections: explicit headings or wording markers"]
    j7["classify_outcome, court, circuit, instance"]
    j8["dedupe by case and year, then by normalized-text hash"]
    j9["chunk_text: at most 230 words, exact substrings with offsets"]
    j10["citation_edges: article plus known law name, reasons and ruling only"]
    j11[("judgments, judgment_texts, judgment_sections, citations_graph")]
    j12[("ingest_rejections")]
    j13["ingest/embed.py: e5 passage embeddings"]
    j0 --> j1 --> j2 --> j3 --> j4 --> j5 --> j6 --> j7 --> j8 --> j9 --> j10 --> j11 --> j13 --> j11
    j4 -->|"rejected, with a reason code"| j12
    j6 -->|"no section found"| j12
  end
```

**The reading-order step.** The source PDFs print the lines of every paragraph bottom-to-top:
the last line first and the first line last, usually as a short right-aligned leftover line. Read
top to bottom, every paragraph comes out backwards line by line. `ingest/layout.py` undoes this
by geometry alone: a paragraph ends, in visual order, at a section heading, at a vertical gap
larger than 1.4 times the usual line pitch, at a page boundary, or after a short line (one that
stops more than 70 points before the left margin). Each group is then reversed. When a
paragraph's first line happens to fill the full width, the short-line rule misses the boundary
and two neighbouring paragraphs come out swapped but internally intact. The measured size of
that residual error is in `docs/ingestion-report.md`; the decision is recorded in ADR-009.

**Laws.** The law corpus is 5,067 chunks from the earlier crawl plus 127 chunks fetched from
laws.boe.gov.sa on 2026-11-16 (نظام المحاكم التجارية: 96 articles and a preamble;
نظام ضمان الحقوق بالأموال المنقولة: 29 articles and a preamble), 5,194 rows in total, all
embedded. The executive regulation of the Commercial Courts Law is not in the corpus (ADR-010).

**Judgments.** The pilot is 5,000 PDFs. Kept, rejected and deduplicated counts,
pseudonymization residue and citation-graph coverage are in `docs/ingestion-report.md`.
Ingestion is idempotent, and embedding is resumable: rows are embedded in id order and
committed per batch, and rows that already have a vector are skipped.

**Normalization.** `text/normalize.py::normalize` is the one function used for indexing, for
queries, for the citation gate and for every keyword matcher that runs on normalized text:
NFKC, remove tatweel and diacritics, fold alef forms, alef maqsura and teh marbuta, convert
Arabic-Indic and Eastern digits, collapse whitespace.

## 7. Retrieval (`retrieval/hybrid.py`)

| Step | Detail |
|---|---|
| Query terms | Normalize, keep tokens of two or more letters or digits, drop a fixed stopword list, de-duplicate |
| Lexical | `to_tsquery('simple', term1 OR term2 ...)` against the `tsv` column, ordered by `ts_rank_cd`, then id; top 50 candidates |
| Dense | The query is embedded with the `query: ` prefix; cosine distance on the `embedding` column, then id; top 50 candidates |
| Fusion | Reciprocal rank fusion with k = 60 (`rrf_fuse`); ties break on the id |
| Filters | Applied inside both queries: law name, tier, status for laws; court, Hijri year range, section for judgments |
| Judgment results | At most one chunk per (judgment, section) |
| Modes | `hybrid` when an embedder is loaded; `lexical` when `EMBED_DEVICE=none` (tests, CI, the offline demo) |

Retrieval numbers on the golden set are in `docs/ingestion-report.md` (`naib eval retrieval`).

## 8. Tool contracts (`tools/`)

Every tool is `run(ctx, args) -> ToolResult`. `payload` is the JSON the model sees, with
retrieved text wrapped in `<source id="...">`. `sources` maps each source id to a `SourceRef`
that the harness keeps for the gate. Source ids are `L<row id>` for a law article and
`J<judgment id>:<section>` for a judgment section.

| Tool | Arguments | Returns | Structured errors |
|---|---|---|---|
| `search_law` | `query`, `law?`, `include_superseded?`, `k?` (1 to 10) | `results[]`: source id, law name, article number, status, snippet of at most 700 characters | `law_not_found`, `no_results` |
| `get_article` | `law`, `number` | `results[]`: the stored parts of that article, at most 5,000 characters each | `law_not_found`, `article_not_found` |
| `search_judgments` | `query`, `court?`, `year_from?`, `year_to?`, `section?`, `k?` | `results[]`: source id, case number, year, court, outcome, section, snippet | `no_results` |
| `get_judgment` | `case_number`, `year?`, `section?`, `offset?` | Metadata and `sections[]`, 2,500 characters per section with `next_offset` | `judgment_not_found`, `ambiguous_case_number`, `section_not_found` |
| `judgments_citing` | `law`, `article`, `k?` | `total` and `results[]` with the matched citation and its surrounding passage | `law_not_found`, `no_citing_judgments` |
| `compute_deadline` | `event_date`, `period`, `unit`, `calendar`, `business_days?` | Both due dates, weekday, `rolled_forward`, `steps[]`, `warnings[]`, `convention` | `invalid_date`, `unsupported_combination`, `out_of_range` |
| `ask_lawyer` | `question`, `options?` | `pause=True`; the lawyer's answer arrives as the tool result on resume | `links_not_allowed` |

Errors common to all tools: `unknown_tool`, `invalid_arguments`. All results are bounded: a list
result stops at 9,000 characters of text and sets `truncated`. `finish` is not a tool in the
registry; its schema is generated per use case from `agent/schemas.py`.

## 9. API surface

| Method and path | Purpose | Responses |
|---|---|---|
| `GET /health` | Process is up | 200 |
| `GET /ready` | Database answers `SELECT 1` | 200, or 503 |
| `GET /config` | Non-secret settings for the UI: evaluation mode, provider, model, tool-call budget | 200 |
| `POST /api/runs` | Start a run. Body: `use_case` (`UC-1`, `UC-2`, `UC-3`), `input`, `mode` (`agent`, `baseline`), `wait` | 200 with the run view; 202 when the run is paused, awaits approval, or `wait` is false; 422 for bad input |
| `GET /api/runs/{id}` | The run view: status, result, gate report, pending question, trace, approvals, meta | 200, 404 |
| `POST /api/runs/{id}/answer` | Answer the `ask_lawyer` question and resume | 200 or 202; 409 when the run is not paused |
| `POST /api/runs/{id}/approval` | Decide the current memo section: `approved`, `edited` (with text) or `rejected` (with an optional note) | 200 or 202; 409 when no section is waiting or the section is not the current one |
| `GET /api/runs/{id}/events` | Server-sent events until a terminal event: `run_started`, `tool_call`, `gate`, `paused`, `resumed`, `awaiting_approval`, `completed`, `failed` | 200 stream |
| `GET /api/runs/{id}/sources/{source_id}` | Full text of a source this run retrieved | 200, 404 |
| `GET /api/runs/{id}/export` | DOCX of the approved memo | 200; 409 until every section is approved |
| `GET /` | The built web UI, when `ui/dist` existed at start-up | static files |

Run input per use case: UC-1 `{"question": ...}`; UC-2 `{"facts": ...}`; UC-3
`{"brief_run_id": <completed UC-2 run>, "position": ...}`. Text input is limited to 20,000
characters. By default there is no authentication: the API is meant for one local user and
binds to 127.0.0.1 by default (`naib serve`). When `LAWYER_ACCESS_CODE` or
`STUDENT_ACCESS_CODE` is set, every `/api/*` route needs `Authorization: Bearer <code>`
(`api/auth.py`; the events route also takes `?access=`), `GET /api/session` returns the role,
and a student code gets 403 on a UC-3 run, on approval and on export.

The event bus is an in-memory dictionary in the API process. The durable record is the
`tool_calls` table; events only make the trace appear while the run is going.

## 10. Baseline and evaluation

- **Baseline** (`baseline/workflow.py`): code calls `search_law` and `search_judgments` once
  each with the raw question and k = 8, through `Harness.call_tool`, so the calls are audited
  and their sources registered like any other. Then `Harness.start_prepared` runs the loop with
  `finish_only`, so the model can only answer. Same model, same index, same answer schema, same
  gate, same single repair round. UC-1 and UC-2 only.
- **Golden set** (`evals/goldenset/commercial.yaml`): 44 items; the validator
  (`eval/goldenset.py`, `scripts/validate_goldenset.py`) checks every law phrase against the
  law JSONL, every judgment phrase against the database text and every expected deadline
  against `compute_deadline`.
- **Runner** (`eval/runner.py`): every item x mode x repetition; a paused run gets a fixed
  neutral answer; results go to `evals/results/<date>-<git sha>/` with a manifest, one raw
  record per run and blinded grading sheets for two human graders. It is resumable and aborts
  after three consecutive failures.
- **Metrics** (`eval/metrics.py`): pure functions over stored records; item-level means with
  bootstrap confidence intervals; paired agent-minus-baseline differences; Cohen's kappa for
  the two graders.
- **Report** (`eval/report.py`): `naib eval report` writes `metrics.json` and
  `docs/eval-report.md` from the raw records only.
- **Injection suite** (`eval/injection.py`, `evals/injection/poisoned_docs.yaml`): ten
  synthetic poisoned judgments, inserted only into a database whose name ends in `_test`.

## 11. Security

| Topic | Design | Code |
|---|---|---|
| Prompt injection | Retrieved text reaches the model only inside `<source>` tags that the system prompt declares untrusted; a source cannot close its own tag. The harness executes only structured tool calls that pass the allow-list and the schema, and the answer always goes through the gate. So an obedient model still cannot make an injected claim, tool or deadline reach the lawyer | `tools/base.py::wrap_source`, `agent/harness.py`, `agent/citation_gate.py` |
| Phishing through `ask_lawyer` | A question or option containing a URL is refused | `tools/ask_lawyer.py` |
| System-prompt disclosure | A summary or open question containing a marker line of the prompt is withheld | `agent/harness.py::_screen_free_text` |
| Personal data | Names pseudonymized and identifiers removed at ingestion; identifiers stripped again from free text of the answer; `naib leak-scan` scans stored texts, audit rows and answers | `ingest/pseudonymize.py`, `cli.py::_cmd_leak_scan` |
| Source access | The source endpoint serves only sources the run retrieved | `api/routes/runs.py::read_source` |
| Secrets | `.env` is gitignored; the API key is a `SecretStr`; `/config` exposes no secret; the browser bundle holds no key | `settings.py`, `api/main.py` |
| Outbound actions | None. The only outputs are the JSON run view and the DOCX download | `api/routes/runs.py` |
| Fetching | Only laws.boe.gov.sa, with `robots.txt` obeyed and TLS verified (ADR-010) | `ingest/boe.py` |

The full review is in `docs/security-review.md`.

## 12. Deployment

| Component | Where it runs | Notes |
|---|---|---|
| `db` | `docker compose up -d db` | `pgvector/pgvector:pg16`, one volume; host port from `DB_PORT` |
| API, harness, tools, UI | `naib serve` (uvicorn, 127.0.0.1:8000) | Serves `ui/dist` when it exists at start-up; build it with `npm run build` in `ui/` |
| Embeddings | Same process, loaded once | `EMBED_DEVICE` = `cuda`, `cpu` or `none`; `none` means lexical retrieval only |
| LLM | Gemini API through the adapter, or the fake provider | `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY` |
| UI development | `npm run dev` in `ui/` | Vite proxies `/api` and `/config` to port 8765 (`docs/ui/README.md`) |

`docker-compose.yml` also defines an `api` service built from `Dockerfile`: a two-stage image
that builds the web page, installs the package with `prompts/`, `data/` and `migrations/`, runs
`alembic upgrade head` and starts uvicorn on port 8000. The image has no torch, so the
container runs with `EMBED_DEVICE=none` (lexical retrieval only), and it does not contain the
knowledge base, so ingestion runs from the host against the same database. The prompts, the
data files and the built UI are resolved relative to the repository root
(`agent/prompts.py::PROMPTS_DIR`, `tools/compute_deadline.py::HOLIDAYS_PATH`), which is why the
package is installed in editable mode inside the image. For hybrid retrieval, run `naib serve`
on the host. The image build was not exercised while this document was written.

## 13. Failure modes

| Failure | Detection | Response | What the lawyer sees |
|---|---|---|---|
| Database down | `/ready` returns 503 | No run can start | An error message in the page |
| Rate limit or provider 5xx | `LLMRateLimitError` | Retried with backoff, at most 5 attempts | A slower run |
| Provider rejects the request, or retries exhausted | `LLMError` | Run status `failed`; the error class name is stored | A failed run; no answer |
| Embedding model not loaded | `EMBED_DEVICE=none` | Lexical retrieval only, by configuration | Normal answers; retrieval is weaker on paraphrase |
| Unreadable or non-commercial PDF | `parse_judgment` | Row in `ingest_rejections` with a reason code | Not in the index |
| Citation fails the gate | `verify_claims` | One repair round, then the claim moves to `unsupported` | The claim is listed as removed, with the reason, in the trace pane |
| All claims fail | `_finish` | `not_found`, label `all_claims_unverified` | A fixed sentence that nothing passed verification |
| Budget hit | `Budget.exhausted`, tool-call counter | Run completes with label `budget_exhausted` | The label and whatever was verified |
| Injected instruction in a source | Not detected as such | Contained by the allow-list, the schemas, the gate and the screening | The answer contains only verified claims |
| Paused run never answered | None | The run stays `paused`; there is no timeout | The question card stays open |

## 14. ADR index

| ADR | Decision | Status |
|---|---|---|
| ADR-001 | One LLM provider adapter; Gemini used for the prototype | Proposed, pending instructor approval |
| ADR-002 | One tool-using agent with hard budgets, not fixed workflows | Accepted |
| ADR-003 | Commercial-law corpus scope and curation rules | Accepted |
| ADR-004 | Deterministic citation gate; citations by `source_id` | Accepted |
| ADR-005 | Autonomy and approval mode per use case | Accepted |
| ADR-006 | Single-tenant local stack | Accepted |
| ADR-007 | Hybrid retrieval over sectioned judgments plus a citation graph | Accepted |
| ADR-008 | Evaluation first: golden set, baseline, metrics from stored records | Accepted |
| ADR-009 | Geometric reading-order reconstruction and rule-based pseudonymization | Accepted |
| ADR-010 | Gap filling from laws.boe.gov.sa with verified TLS | Accepted |

## 15. Known gaps

| Gap | Where |
|---|---|
| Access control is two shared codes (lawyer, student), off by default; no per-user accounts, no rate limiting | `api/auth.py` |
| No cancel or timeout for a paused run | `agent/harness.py` |
| Only the latest decision per memo section is stored; the rejection note is passed to the model but not stored in `approvals` | `agent/harness.py::decide` |
| No corpus hash per run | `store/models.py::Run` |
| The compose `api` image serves lexical retrieval only and has no knowledge base (see §12) | `Dockerfile` |
| The event bus is in memory, so live events do not survive a restart (the trace does) | `api/events.py` |
| Official Eid holiday spans are not recorded; `compute_deadline` warns instead | `data/holidays.yaml` |
| The executive regulation of the Commercial Courts Law is not in the corpus | ADR-010 |
