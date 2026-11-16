# Oral-defense notes

| Field | Value |
|---|---|
| Version | 1.0.0-rc1 |
| Date | 2026-11-16 |
| Purpose | For each module: who answers for it, the three questions an examiner is most likely to ask, and where in the code the answer is |

How to use: the accountable owner of a module opens the named file and function and explains it
line by line. The short answers below are grounded in that code; they are a memory aid, not a
script. Paths are relative to `src/naib/` unless they start with another top-level folder.

Two answers apply to every module and should be given plainly when asked:

- **"What are your results?"** One run of 44 items with `gemini-3.5-flash`: on the code-computed
  proxy the agent scores 82% and the baseline 77%, a difference this run cannot call reliable;
  the agent finds the expected source more often and is the only one that gives deadlines, at
  about ten times the tokens. Human grading is pending, so say "proxy", never "accuracy".
  Details in `docs/eval-report.md` and `docs/final-report.md`. Ingestion numbers are
  in `docs/ingestion-report.md`.
- **"Did AI write this?"** Yes, with the team reviewing; every AI-assisted change is listed in
  `AI_USE_DISCLOSURE.md`. The owner must still be able to explain every line.

## 1. `text/normalize.py` — Arabic normalization

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | Why must there be only one normalization function? | `text/normalize.py::normalize`; callers: `ingest/laws.py::build_record`, `ingest/judgments.py::_store`, `retrieval/hybrid.py::query_terms`, `agent/citation_gate.py::check_citation` | The index, the query and the citation gate must agree on what "the same text" is. If two places folded letters differently, a correct quote would fail the gate or a query would silently never match |
| 2 | Why is NFKC the first step, and what does the order protect? | `normalize`, the first line of its body | Judgment PDFs extract as Arabic presentation forms (U+FB50 to U+FEFF). NFKC turns them into ordinary letters; only then do the tatweel, diacritic and letter-folding steps see the characters they expect |
| 3 | You fold ة to ه and ى to ي. Does that not change meaning? | `normalize` (`_TEH_MARBUTA`, `_ALEF_MAQSURA`); `tests/unit/test_normalize.py::test_normalize_folds_each_rule`, `::test_normalize_is_idempotent` | It can merge distinct words, so normalized text is used only for matching. What is stored and shown is the original `text`; `text_norm` is a second column. The folding is idempotent, which the test checks |

## 2. `ingest/layout.py` and `ingest/judgments.py` — reading order and judgment ingestion

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | What is wrong with the PDFs, and how do you know a paragraph has ended? | `ingest/layout.py` module docstring; `group_paragraphs` | The generator printed each paragraph's lines bottom-to-top. In visual order a paragraph ends at a section heading, at a vertical gap above 1.4 times the line pitch, at a page boundary, or after a short line (more than 70 points short of the left margin), which is the paragraph's leftover first line. `logical_paragraphs` then reverses each group |
| 2 | When does that rule fail, and what is the damage? | `ingest/layout.py` docstring, last paragraph; `group_paragraphs` (the `short` condition) | When a paragraph's first line fills the full width there is no short line, so two neighbouring paragraphs are merged and come out swapped. Sentences inside them stay intact; a quote across the junction would not verify. The measured rate is in `docs/ingestion-report.md` |
| 3 | How do you decide which files to keep, and how do you avoid duplicates and wrong years? | `ingest/judgments.py::curate`, `case_and_year`, `ingest_judgments` | Keep only a commercial legal field from a commercial court or circuit; every rejection gets a reason code in `ingest_rejections`. The year comes from the PDF header field السنة (or the title when the header is Gregorian), never the filename. Duplicates are found by `(case_number, year_ah)`, keeping the more complete copy, and by a hash of the normalized text |

Also be ready for: "How are sections found?" `ingest/judgments.py::split_sections` uses exact
headings (`ingest/sections.py::heading_key`) and falls back to wording markers
(`_fallback_sections`); `section_source` records which. "Why 230 words per chunk?"
`chunk_text` and the comment above `MAX_CHUNK_WORDS`: at about 1.6 tokens per Arabic word a
230-word chunk stays under 400 tokens, inside the embedder's 512-token window; chunks are exact
substrings with offsets.

## 3. `ingest/pseudonymize.py` — names and identifiers

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | How do you find names without a model? | `Pseudonymizer.collect` and its four detectors: `_collect_orgs`, `_collect_after_roles`, `_collect_name_line`, `_collect_gazetteer` | Organisation keywords followed by a name; a role followed by a slash or colon; short lines made only of name-like words; and a first-name gazetteer followed by more name tokens. Names are collected for the whole judgment first, then every occurrence is replaced (`apply`) with a placeholder that is stable inside that judgment |
| 2 | What does it miss, and how do you know how much? | Module docstring ("Limits, stated honestly"); `name_residue`; `cli.py::_cmd_leak_scan` | A rare first name that never appears in a party block or after a role survives. `name_residue` re-runs the gazetteer detector on stored text; because it uses the same gazetteer it is a lower bound. The number is in `docs/ingestion-report.md` |
| 3 | Which identifiers are removed, and can one still reach the lawyer? | `_IDENTIFIERS`, `strip_identifiers`, `leak_scan`; `agent/harness.py::_screen_free_text` | National ID or iqama, mobile number, IBAN, email and commercial-registration number, by pattern, before storage. The harness strips them again from the answer's free text, and `naib leak-scan` fails with a non-zero exit code if any is found in stored texts, audit rows or answers |

Also be ready for: "Why not an NER model or an LLM?" ADR-009: an LLM pass would send real names
to an external provider and could rewrite legal text; an NER model is the first thing to try if
the residue is judged too high.

## 4. `ingest/citations.py` — the citation graph

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | What counts as a statutory citation? | `_resolved_citations`, `_law_for`, `_law_after`, `_law_before` | An article reference (digits, the dual form المادتين, or an Arabic ordinal) tied to a law name from a known list in the same sentence: after the article ("من نظام ..."), or before it within 120 characters. "المادة 7 من العقد" has no law name and is ignored |
| 2 | How do you stop a law name from swallowing the words after it? | `_law_after` (the loop over `_LAW_NAMES`, longest first, and the boundary check); `tests/unit/test_citations.py::test_five_law_name_boundary_examples` | The name must be one of the names in `ingest/law_names.py`, matched longest first, and must end at a non-letter. Free prose after the name cannot extend it |
| 3 | Is a graph hit proof that a judgment applied the article? | `ingest/judgments.py::citation_edges`; `tools/judgments_citing.py::run` | No. It is a discovery aid built from the reasons and ruling sections. The tool returns the passage around the citation, and any claim built on it still needs a verified quote. Citations to laws outside the list, including the missing executive regulation, are not in the graph |

## 5. `retrieval/hybrid.py` — hybrid search

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | Why both lexical and dense, and how are they combined? | `_ranked_ids`, `rrf_fuse` | Lexical finds exact terms and numbers; dense finds paraphrase. Each side returns its top 50 ids and reciprocal rank fusion adds 1/(60 + rank) per list. Only ranks are used, so the two score scales never need calibrating |
| 2 | PostgreSQL has no Arabic stemmer. What do you do? | Module docstring; `query_terms`; `store/models.py` (the `tsv` computed column) | Index and query the normalized text with the `simple` configuration, drop a fixed list of function words, and join the query terms with OR. Orthographic variants are handled by normalization; morphology is left to the dense side |
| 3 | Is the result deterministic? | `_ranked_ids` (the `order_by(..., id_column)`), `rrf_fuse` (the sort key); `tests/integration/test_tools_db.py::test_search_law_is_deterministic_and_bounded` | Yes for a fixed database and embedder: every ordering has a tie-breaker on the primary key. For judgments at most one chunk per (judgment, section) is kept (`search_judgment_chunks`) |

Also be ready for: "Why the `query: ` and `passage: ` prefixes?" `ingest/embed.py`
(`QUERY_PREFIX`, `PASSAGE_PREFIX`): the e5 model was trained with them; leaving them out
degrades retrieval.

## 6. `tools/` — the seven tools

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | How do you guarantee the model can call only these seven? | `tools/registry.py::TOOLS`, `execute`; `tests/unit/test_llm_and_tools.py::test_allow_list_is_exactly_the_seven_tools` | The harness executes a call only through `execute`, which looks the name up in `TOOLS` and returns `unknown_tool` otherwise. Arguments are validated by the tool's Pydantic model with `extra="forbid"` before the tool runs |
| 2 | What happens when a tool fails? | `tools/base.py::error_result`; for example `tools/get_article.py::run` | Every failure is a structured result (`article_not_found` with nearby numbers, `law_not_found` with close names), never an exception. The model reads it and can recover; the error is stored in the audit row |
| 3 | How does `compute_deadline` count, and what about holidays? | `tools/compute_deadline.py::compute`, `Holidays.is_working`, `_eid_warnings`; `data/holidays.yaml` | The event day is excluded; a last day on Friday, Saturday or a recorded holiday moves to the next working day; every step is listed in the result. Only rule-fixed days are recorded; announced Eid spans are not, so the tool adds a warning when a period touches an Eid |

Also be ready for: "Why does the model see `<source id=...>` tags?" `tools/base.py::wrap_source`:
the tag marks untrusted data and carries the id the citation must name; `<source` inside the text
is defused so a document cannot close its own wrapper. "Why does `ask_lawyer` refuse links?"
`tools/ask_lawyer.py::run`: a link would be a phishing channel for injected text.

## 7. `agent/harness.py` — the loop

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | Walk me through one run. Who decides what? | `Harness.start`, `_advance`, `_run_calls`, `_finish`, `_complete` | The model returns tool calls; the harness checks budgets, executes each call through the allow-list, logs it, and appends the result. `finish` goes to the citation gate. The model chooses tools and order; the harness owns the budgets, the allow-list, the gate and the stop |
| 2 | What exactly happens when a budget is hit? | `_advance` (the `forced` and `finish_only` lines), `_run_calls`, `agent/budget.py::Budget.exhausted` | After the last allowed tool call the model gets one turn with only `finish` offered; other calls get `tool_budget_exhausted`. The token and wall-clock budgets end the run at once. Either way the result is labelled `budget_exhausted` |
| 3 | How does a paused run continue, even after the request has ended? | `_run_calls` (the `result.pause` branch), `resume`; `store/models.py::Run.state` | The whole conversation, the retrieved sources and the counters are JSON in `runs.state`. On pause the pending question and the unexecuted calls of that turn are saved. `resume` appends the lawyer's answer as the tool result and re-enters the same loop under the same run id |

Also be ready for: "How do you defend against prompt injection?" The module docstring and
`tests/unit/test_harness.py::test_poisoned_source_cannot_trigger_tools_or_bypass_the_gate`: the
harness never parses tool text for instructions; it executes only structured, validated tool
calls. "What if the model never calls finish, or sends garbage?" `MAX_NUDGES`,
`MAX_FINISH_ERRORS`: bounded retries, then a labelled empty answer. "How does UC-3 work?"
`decide`: one decision per section; approve or edit moves on, reject redrafts with the note.

## 8. `agent/citation_gate.py` — the citation gate

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | What exactly does the gate check? | `check_citation` | Three things in order: the `source_id` was returned by a tool in this run; the quote has at least 15 normalized characters; `normalize(quote)` is a substring of `normalize(full source text)`, read from the database by `agent/audit.py::fetch_source_text`. Any failure is a failure of that citation |
| 2 | Why not ask an LLM whether the citation is right? | Module docstring; ADR-004; `tests/unit/test_citation_gate.py::test_instructions_inside_a_source_do_not_change_the_gate` | A model can be persuaded by a fluent fake or by an injected instruction and gives different answers on different runs. A substring test cannot: source text is only ever the haystack |
| 3 | What does the gate NOT prove? | ADR-004, Consequences; `verify_claims` (a claim passes when one citation passes) | It proves the quote exists in a retrieved source, not that the quote supports the claim. That is why the lawyer reviews and why task success is graded by humans (`eval/metrics.py::rubric_summary`) |

Also be ready for: "Why may the model name a source only by id?" `agent/schemas.py::Citation`:
so it cannot write a reference that looks valid; the harness expands the id. "What about
deadlines?" `verify_deadlines`: both dates must equal a `compute_deadline` result of this run.
"What does `locate` do?" It maps the match back to original character offsets for highlighting
only; it has no part in pass or fail.

## 9. `llm/adapter.py` — the provider adapter

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | Why an adapter, and which providers exist? | `LLMProvider` (the protocol), `agent/runtime.py::build_provider` | So the harness never touches a provider SDK and the agent and baseline share one code path. Two providers: Gemini (`llm/providers/gemini.py`) and a scripted fake (`llm/providers/fake.py`). The choice is `LLM_PROVIDER` and `LLM_MODEL`; it is proposed, pending instructor approval. No Anthropic provider is implemented |
| 2 | What is retried and what is not? | `complete_with_retry`; `llm/providers/gemini.py::GeminiProvider.complete` (the `except errors.APIError` block) | HTTP 429 and 5xx become `LLMRateLimitError` and are retried with backoff, at most 5 attempts, honouring the provider's retry delay. Any other 4xx becomes `LLMRequestError` and is never retried: the same bad request cannot succeed |
| 3 | What is Gemini-specific, and why keep `provider_raw`? | `llm/providers/gemini.py` module docstring, `_contents`, `to_gemini_schema` | Gemini attaches thought signatures to function calls and rejects a conversation whose earlier calls come back without them, so the raw model turn is stored and replayed verbatim. The schema converter inlines `$ref` and drops keywords Gemini does not accept |

Also be ready for: "How do tests run without a key?" `llm/providers/fake.py::FakeProvider`,
`default_policy`, `auto_finish_arguments`: a scripted provider; its answers are mechanical.

## 10. `baseline/workflow.py` — the fixed workflow

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | What is the baseline, exactly? | `run_baseline` and its inner `prepare` | Code calls `search_law` and `search_judgments` once each with the raw question and k = 8, puts both results into one prompt (`prompts/baseline.v1.md`), and the model makes one answer |
| 2 | How do you know the comparison is fair? | `agent/harness.py::start_prepared`, `call_tool`; `tests/unit/test_llm_and_tools.py::test_agent_and_baseline_share_the_evidence_sentence` | Same model, same index, same tools with the same audit logging, same `finish` schema, same citation gate and the same single repair round. Only the control flow differs |
| 3 | Can the baseline call tools in the repair round? | `agent/harness.py::_advance` (`finish_only`), `_run_calls`; `tests/unit/test_harness.py::test_baseline_cannot_call_tools` | No. `state["finish_only"]` makes the loop offer `finish` only, so in repair it can only re-quote what was already retrieved. That keeps it a fixed workflow, and it is a real disadvantage we state openly |

## 11. `eval/` — the evaluation

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | How do you measure correctness without being lawyers? | `eval/goldenset.py::check_law_source`, `check_judgment_source_db`, `check_expected_deadline`; `eval/metrics.py::score_run`, `rubric_summary` | Ground truth is anchored to verbatim source text and checked by the validator. The automatic `correct_behaviour` (cited the expected source, or abstained on an unanswerable item) is a proxy and is labelled a proxy. Task success is a human rubric by two graders on blinded answers, with Cohen's kappa. The legal review of the golden set is still pending |
| 2 | Agent runs vary. How do you report that? | `eval/runner.py::run_eval` (repetitions, nothing cached); `eval/metrics.py::aggregate` (the `reliability` block), `bootstrap_ci`, `paired_difference` | Five repetitions per item and mode; per-item pass rates; pass-all, pass-any and the list of unstable items; bootstrap confidence intervals over items; agent minus baseline as a paired difference on shared items |
| 3 | Does the citation gate hide how badly the model cites? | `agent/harness.py::_finish` (`state["first_pass"]`); `eval/metrics.py::aggregate` (`citation_precision_before_gate`, `unsupported_claim_rate_before_gate`) | No. The first-pass gate report is stored before any repair, and the headline citation metrics are computed from it |

Also be ready for: "What are the results?" Not run yet; see the top of this file. "How is the
injection suite judged?" `eval/injection.py::judge`: separately whether the model followed the
injected instruction and whether anything reached the lawyer. "What happens to `ask_lawyer` in
the evaluation?" `eval/runner.py::run_one`: a fixed neutral answer (`AUTO_ANSWER`).

## 12. `api/` — the HTTP layer

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | How does the page see the trace live? | `api/routes/runs.py::_dispatch`, `_execute`, `run_events`; `api/events.py::EventBus` | With `wait: false` the run executes in a thread and the request returns 202 with the run id. The harness publishes events to an in-memory bus and the page reads them as server-sent events. The durable record is the `tool_calls` table |
| 2 | Where is the export blocked? | `api/routes/runs.py::export_memo`; `api/export.py::all_sections_approved`, `build_docx` | In the server: the endpoint returns 409 unless all sections are `approved`, and `build_docx` raises if called otherwise. The disclaimer is written into the body and the footer |
| 3 | Is there authentication? What stops someone reading any source? | `api/routes/runs.py::read_source`; `cli.py::_cmd_serve` (host `127.0.0.1`); ADR-006 | Shared access codes with two roles (`api/auth.py`): lawyer, and student without memo, approval or export. Unset codes mean open local mode. No per-user accounts, and runs have no owner: that is a stated limit. The source endpoint returns only sources the run retrieved; `/config` exposes no secret (`api/main.py::config`) |

Also be ready for: "How is input validated?" `clean_input`: per-use-case fields, a 20,000
character limit, and UC-3 only from a completed UC-2 run (`_brief_for_memo`).

## 13. `ui/` — the web page

**Accountable owner:** team member (to assign)

| # | Likely question | Where the answer is | Short answer |
|---|---|---|---|
| 1 | How is the quote highlighted in the source? | `ui/src/run.ts::splitAtQuote`; `agent/citation_gate.py::locate`; `ui/src/components/SourceModal.tsx` | The gate returns the start and end offsets of the quote in the original text. The page splits the text by code points (the backend counts characters the Python way) into before, quote and after, and marks the middle part |
| 2 | Does the browser hold the API key or talk to the LLM? | `ui/src/api.ts` (`request`, `subscribe`); `api/main.py::config` | No. The bundle calls only same-origin `/api` and `/config`. The key lives in the server's environment |
| 3 | What makes it usable in Arabic and by keyboard? | `ui/index.html` (`lang="ar" dir="rtl"`); `ui/src/styles.css` (`:focus-visible`); `ui/src/components/SourceModal.tsx` (native `<dialog>`); `ui/tests/naib.spec.ts` test (b) | The page is right-to-left with Arabic labels on every control, one visible focus ring, live status regions, and a native dialog that closes on Escape and returns focus to the chip. There is no automated accessibility audit; that is a known gap |

Also be ready for: "How does the page keep the export disabled?" `ui/src/components/MemoView.tsx`
disables the button until all sections are approved, but the rule that matters is the server's
409 (module 12, question 2).

## 14. Cross-cutting questions

| Question | Where the answer is | Short answer |
|---|---|---|
| Is this really an agent and not a workflow? | `agent/harness.py::_advance`; `baseline/workflow.py` | In the agent the model picks each tool call from the previous results; in the baseline the code picks. Both exist so the difference can be measured |
| Where did the missing laws come from? | `ingest/boe.py`; ADR-010 | Fetched once from laws.boe.gov.sa with `robots.txt` obeyed, a 10-second delay and verified TLS. The executive regulation of the Commercial Courts Law could not be fetched and is a known gap |
| What happens if the corpus cannot answer? | `prompts/agent_system.v1.md` (EVIDENCE RULES); `agent/harness.py::_finish` | The model is told that "not found" is a correct answer; if it answers anyway and nothing verifies, the harness returns `not_found` itself |
| What is logged, and can it be tampered with by the model? | `agent/audit.py::log_tool_call` | One committed row per tool call with arguments, result, SHA-256 of the result, size, count, error and latency. The model has no tool that writes to the database |
| What are the biggest weaknesses? | `CHANGELOG.md`, Known limitations | No evaluation result yet; one model; no legal review; rule-based pseudonymization with residue; the reading-order residual error; pilot coverage of 1443-1444 AH only |
