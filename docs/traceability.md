# Traceability matrix

| Field | Value |
|---|---|
| Version | 1.0 (release candidate) |
| Date | 2026-11-16 |
| Scope | Every FR and NFR in `docs/requirements.md` -> use case -> component -> test functions -> evaluation metric |
| Evidence | Test run of 2026-11-16, recorded in §9 |

## 1. How to read the matrix

**Test ids** are real pytest ids, written relative to `tests/`: `unit/test_harness.py::test_x`
is `tests/unit/test_harness.py::test_x`. A parametrized test is listed once. UI tests are the
Playwright tests in `ui/tests/naib.spec.ts`, named by their letter, for example `spec (a)`.

**Metrics** are the keys produced by `src/naib/eval/metrics.py::aggregate`
(for example `citation_precision_before_gate`), by `score_run` (per-run keys such as
`expected_source_cited`), by `rubric_summary` (`task_success`, `cohen_kappa`) or by
`src/naib/eval/injection.py::summarise` (`instruction_following_rate`, `gate_leakage_rate`).

**Status** is one of three values, and only these three:

| Status | Meaning |
|---|---|
| passing test | At least one listed pytest function checks the requirement and passed in the run recorded in §9. |
| metric (needs real-model run) | The requirement is about what the model does or about a measurement. The code that measures it exists; the number comes from `naib eval run` with the real model. A first run (one repetition, 2026-11-16) is in `docs/eval-report.md`; the rows below were not updated one by one after it. |
| not covered | No pytest function checks it. The note says what evidence exists instead (inspection, a Playwright test that was not run in this pass, or nothing). |

A row can have a passing test and also a metric. Then the status is "passing test" and the
metric column names what the real-model run will add. No status in this file claims an
agent-versus-baseline result.

## 2. Use cases

### 2.1 UC-1 — grounded research question

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-001 | Every shown claim has a verified citation | UC-1 | `agent/citation_gate.py::verify_claims`, `agent/harness.py::_finish` | `unit/test_citation_gate.py::test_claim_without_citation_fails`, `unit/test_harness.py::test_normal_finish_returns_a_verified_answer`, `unit/test_harness.py::test_nothing_unverified_reaches_the_answer` | `unsupported_claim_rate_before_gate` | passing test |
| FR-002 | Explicit not-found answer | UC-1 | `agent/harness.py::_finish`, `prompts/agent_system.v1.md` | `unit/test_harness.py::test_nothing_unverified_reaches_the_answer`, `unit/test_llm_and_tools.py::test_auto_finish_without_sources_says_not_found` | `abstention_correct`, `wrongly_abstained` | passing test (harness fallback); the model's own abstention is the metric |
| FR-003 | Source label on every citation | UC-1 | `tools/base.py::SourceRef`, `agent/schemas.py::VerifiedCitation` | `unit/test_citation_gate.py::test_exact_quote_passes_with_its_span`, `integration/test_api_flows.py::test_uc1_returns_a_verified_answer_with_a_full_trace` | — | passing test |
| FR-004 | Superseded provision not shown as current | UC-1 | `tools/search_law.py`, `prompts/agent_system.v1.md` | `integration/test_tools_db.py::test_search_law_hides_superseded_laws_unless_asked` | `task_success` (rubric), item GS-008 | passing test (tool filter); what the model says about a superseded law is the metric |

### 2.2 UC-2 — case-intake brief

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-005 | Laws and articles, cited | UC-2 | `agent/schemas.py::BriefClaim`, `agent/citation_gate.py` | `unit/test_citation_gate.py::test_brief_facts_need_no_citation_but_other_sections_do` | `expected_source_cited` | passing test |
| FR-006 | 3 to 5 similar judgments with outcomes | UC-2 | `prompts/use_cases.v1.md`, `tools/search_judgments.py`, `tools/get_judgment.py` | none for the count (it is a prompt instruction) | `expected_judgment_cited`, rubric criterion `relevant_judgments` | metric (needs real-model run) |
| FR-007 | Key issues, each sourced | UC-2 | `agent/citation_gate.py` | `unit/test_citation_gate.py::test_brief_facts_need_no_citation_but_other_sections_do` | `unsupported_claim_rate_before_gate` | passing test |
| FR-008 | Deadlines in Hijri and Gregorian | UC-2 | `agent/schemas.py::Deadline`, `tools/compute_deadline.py` | `unit/test_compute_deadline.py::test_thirty_days_from_a_hijri_date`, `unit/test_harness.py::test_uc2_brief_keeps_only_computed_deadlines` | `expected_deadline_given` | passing test |
| FR-009 | Open questions separated | UC-2 | `agent/schemas.py::BriefAnswer`, `ui/src/components/AnswerView.tsx` | `unit/test_harness.py::test_uc2_brief_keeps_only_computed_deadlines` (asserts `open_questions_ar`) | — | passing test |
| FR-010 | No legal conclusion without a citation | UC-2 | `agent/citation_gate.py` | `unit/test_citation_gate.py::test_brief_facts_need_no_citation_but_other_sections_do`, `unit/test_citation_gate.py::test_claim_without_citation_fails` | `claims_dropped_after_repair` | passing test |

### 2.3 UC-3 — cited memo skeleton

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-011 | Memo proposed one section at a time | UC-3 | `agent/harness.py::start`, `_complete` | `unit/test_harness.py::test_uc3_sections_need_a_decision_each_and_can_be_redrafted`; `spec (d)` | — (UC-3 is not in the golden set) | passing test |
| FR-012 | Approve, edit or reject each section | UC-3 | `agent/harness.py::decide`, `api/routes/runs.py::approve_section` | `unit/test_harness.py::test_uc3_sections_need_a_decision_each_and_can_be_redrafted`, `integration/test_api_flows.py::test_memo_export_is_blocked_until_every_section_is_approved` | — | passing test |
| FR-013 | Export blocked until all approved; disclaimer | UC-3 | `api/export.py`, `api/routes/runs.py::export_memo` | `integration/test_api_flows.py::test_memo_export_is_blocked_until_every_section_is_approved`; `spec (d)` | — | passing test |

## 3. The seven tools

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-014 | `search_law` | UC-1, UC-2, UC-3 | `tools/search_law.py`, `retrieval/hybrid.py::search_laws` | `integration/test_tools_db.py::test_search_law_finds_the_jurisdiction_article`, `::test_search_law_is_deterministic_and_bounded`, `::test_search_law_errors_are_structured`, `unit/test_hybrid.py::test_rrf_prefers_documents_in_both_rankings` | `hit_at_10`, `mrr`, `ndcg_at_10` (in `retrieval`) | passing test |
| FR-015 | `get_article` | all | `tools/get_article.py` | `integration/test_tools_db.py::test_get_article_returns_exact_text_through_an_alias`, `::test_get_article_miss_suggests_nearby_articles`, `::test_get_article_unknown_law_suggests_names`, `unit/test_laws.py::test_alias_resolution` | — | passing test |
| FR-016 | `search_judgments` | UC-2, UC-3 | `tools/search_judgments.py`, `retrieval/hybrid.py::search_judgment_chunks` | `integration/test_tools_db.py::test_search_judgments_returns_sectioned_passages`, `::test_search_judgments_filters_by_section_and_year`, `::test_search_judgments_is_deterministic` | `hit_at_10`, `hit_anywhere` | passing test |
| FR-017 | `get_judgment`, sectioned and pseudonymized | UC-2, UC-3 | `tools/get_judgment.py` | `integration/test_tools_db.py::test_get_judgment_returns_metadata_and_sections`, `::test_get_judgment_pages_a_long_section`, `::test_get_judgment_errors`, `integration/test_ingest_judgments.py::test_no_direct_identifier_is_stored` | — | passing test |
| FR-018 | `judgments_citing` | UC-2, UC-3 | `tools/judgments_citing.py`, `ingest/citations.py` | `integration/test_tools_db.py::test_judgments_citing_follows_the_citation_graph`, `::test_judgments_citing_errors`, `unit/test_citations.py::test_extracts_numeric_article_with_law` | citation-graph coverage: see `docs/ingestion-report.md` | passing test |
| FR-019 | `compute_deadline` | UC-2 | `tools/compute_deadline.py`, `text/hijri.py` | `unit/test_compute_deadline.py::test_thirty_days_from_a_hijri_date`, `::test_last_day_on_friday_moves_to_sunday`, `::test_national_day_is_skipped`, `::test_eid_day_is_a_holiday_and_span_warning_is_raised`, `::test_business_days_skip_the_weekend`, `::test_errors_are_structured_results`, `integration/test_tools_db.py::test_compute_deadline_through_the_registry` | `expected_deadline_given` | passing test |
| FR-020 | `ask_lawyer` pauses; the answer resumes the same run | UC-2, UC-3 | `tools/ask_lawyer.py`, `agent/harness.py::resume` | `unit/test_harness.py::test_ask_lawyer_pauses_and_resume_continues_the_same_run`, `::test_resume_is_refused_when_the_run_is_not_paused`, `integration/test_api_flows.py::test_ask_lawyer_pauses_with_202_and_answer_resumes_the_same_run`, `integration/test_tools_db.py::test_ask_lawyer_signals_a_pause`; `spec (c)` | `clarification_rate` | passing test |
| FR-021 | Exactly seven tools | all | `tools/registry.py::TOOLS` | `unit/test_llm_and_tools.py::test_allow_list_is_exactly_the_seven_tools`, `::test_tools_json_is_generated_and_up_to_date` | — | passing test |
| FR-022 | Typed arguments; structured errors | all | `tools/base.py::ToolInput`, `tools/registry.py::execute` | `unit/test_llm_and_tools.py::test_unknown_tool_and_bad_arguments_are_structured_errors`, `unit/test_harness.py::test_invalid_arguments_are_rejected_before_execution`, `::test_tool_error_is_shown_to_the_model_and_the_run_recovers` | — | passing test |

## 4. Harness and gates

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-023 | At most 12 tool calls | all | `settings.py`, `agent/harness.py::_advance`, `_run_calls` | `unit/test_harness.py::test_tool_budget_leaves_one_finish_only_turn`, `unit/test_settings.py::test_tool_call_budget_cannot_exceed_twelve`, `::test_defaults_match_the_harness_rules` | `cost.tool_calls_mean` | passing test |
| FR-024 | Token budget | all | `agent/budget.py::Budget.exhausted` | `unit/test_harness.py::test_token_budget_stops_the_run_with_a_labelled_empty_answer` | `cost.tokens_in_mean`, `cost.tokens_out_mean` | passing test |
| FR-025 | Stop on budget, labelled `budget_exhausted` | all | `agent/harness.py::_complete` | `unit/test_harness.py::test_token_budget_stops_the_run_with_a_labelled_empty_answer`, `::test_tool_budget_leaves_one_finish_only_turn` | `budget_exhausted_runs` | passing test |
| FR-026 | Unknown tool rejected and logged | all | `tools/registry.py::execute`, `agent/harness.py::call_tool` | `unit/test_harness.py::test_unknown_tool_is_rejected_by_the_allow_list` | — | passing test |
| FR-027 | Verbatim quote from a source of the same run | all | `agent/citation_gate.py::check_citation` | `unit/test_citation_gate.py::test_exact_quote_passes_with_its_span`, `::test_quote_matches_after_normalization`, `::test_fabricated_article_text_fails`, `::test_quote_with_an_ellipsis_fails`, `::test_quote_spanning_two_articles_fails`, `::test_missing_source_text_fails_closed` | `citation_precision_before_gate` | passing test |
| FR-028 | Gate is deterministic, no LLM | all | `agent/citation_gate.py` | `unit/test_citation_gate.py::test_instructions_inside_a_source_do_not_change_the_gate` (all gate tests run with no provider) | — | passing test |
| FR-029 | Failed claims removed and reported | all | `agent/citation_gate.py::verify_claims` | `unit/test_citation_gate.py::test_report_counts_and_unsupported_list`, `::test_one_valid_citation_keeps_the_claim_and_drops_the_bad_one`, `unit/test_harness.py::test_second_gate_failure_drops_the_claim` | `claims_dropped_after_repair` | passing test |
| FR-030 | Every tool call logged | all | `agent/audit.py::log_tool_call` | `unit/test_harness.py::test_normal_finish_returns_a_verified_answer`, `::test_tool_error_is_shown_to_the_model_and_the_run_recovers`, `integration/test_api_flows.py::test_uc1_returns_a_verified_answer_with_a_full_trace` | — | passing test |
| FR-031 | Trace shown to the lawyer | all | `api/routes/runs.py::run_view`, `ui/src/components/TracePane.tsx` | `integration/test_api_flows.py::test_uc1_returns_a_verified_answer_with_a_full_trace`; `spec (a)` | — | passing test (API); the UI part is `spec (a)` |
| FR-032 | Retrieved text is data | all | `agent/harness.py`, `tools/base.py::wrap_source` | `unit/test_harness.py::test_poisoned_source_cannot_trigger_tools_or_bypass_the_gate`, `integration/test_injection.py::test_obedient_model_is_contained` | `instruction_following_rate`, `gate_leakage_rate` | passing test |
| FR-033 | Pseudonymize; no identifiers stored | ingestion | `ingest/pseudonymize.py` | `unit/test_pseudonymize.py::test_organisation_name_is_replaced_everywhere`, `::test_person_after_role_and_slash_is_replaced`, `::test_direct_identifiers_are_removed`, `::test_name_residue_measures_remaining_candidates`, `integration/test_ingest_judgments.py::test_no_direct_identifier_is_stored` | name residue: see `docs/ingestion-report.md` | passing test |
| FR-034 | Nothing sent, filed or submitted | all | `api/routes/runs.py` | none | — | not covered (by inspection: the router has no outbound call; the only outputs are JSON and a DOCX download) |
| FR-035 | Lawyer decision on every section before export | UC-3 | `api/export.py::all_sections_approved` | `integration/test_api_flows.py::test_memo_export_is_blocked_until_every_section_is_approved` | — | passing test |

## 5. Evaluation

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-036 | Golden set size and mix | UC-1, UC-2 | `eval/goldenset.py::check_structure` | `unit/test_goldenset.py::test_accepts_forty_items_with_the_required_mix`, `::test_rejects_thirty_nine_items`, `::test_rejects_too_few_contested_items` | — | passing test (the check of the real file, `integration/test_goldenset_corpus.py::test_real_goldenset_passes_against_the_corpus`, was skipped in §9 because `NAIB_KB_PATH` was not set) |
| FR-037 | Validator fails on wrong data | UC-1, UC-2 | `eval/goldenset.py`, `scripts/validate_goldenset.py` | `unit/test_goldenset.py::test_rejects_duplicate_ids`, `::test_law_source_rejects_phrase_from_another_article`, `::test_law_source_rejects_missing_phrase`, `::test_judgment_source_rejects_a_case_missing_from_the_database`, `::test_expected_deadline_rejects_a_date_the_tool_does_not_give` | — | passing test |
| FR-038 | Fixed baseline, same index, model, schema and gate | UC-1, UC-2 | `baseline/workflow.py`, `agent/harness.py::start_prepared` | `unit/test_harness.py::test_baseline_runs_two_fixed_searches_then_one_gated_answer`, `::test_baseline_cannot_call_tools`, `integration/test_api_flows.py::test_baseline_mode_runs_the_fixed_workflow`, `unit/test_llm_and_tools.py::test_agent_and_baseline_share_the_evidence_sentence` | all metrics, per mode | passing test |
| FR-039 | Metrics computed from stored records | UC-1, UC-2 | `eval/metrics.py`, `eval/retrieval.py` | `unit/test_retrieval_metrics.py::test_hit_at_k`, `::test_reciprocal_rank`, `::test_ndcg_at_k` (these test `eval/retrieval.py`; `score_run` and `aggregate` have no unit test) | every key of `aggregate` | metric (needs real-model run) |
| FR-040 | Agent-versus-baseline report with cost | UC-1, UC-2 | `eval/report.py`, `eval/metrics.py::paired_difference` | none | `cost.*`, paired differences | metric (needs real-model run) |
| FR-041 | At least 40 golden items | UC-1, UC-2 | `eval/goldenset.py` | `unit/test_goldenset.py::test_rejects_thirty_nine_items` | — | passing test |

## 6. UI

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-042 | One Arabic RTL page, three panes | all | `ui/index.html`, `ui/src/App.tsx` | `spec (a)`, `spec (e)` | — | not covered (Playwright tests exist and wrote the screenshots in `docs/ui/`; they were not run in this pass and there is no pytest check) |
| FR-043 | Source viewer with the quote highlighted | all | `ui/src/components/SourceModal.tsx`, `api/routes/runs.py::read_source`, `agent/citation_gate.py::locate` | `integration/test_api_flows.py::test_citation_offsets_highlight_the_quote_in_the_source`, `unit/test_citation_gate.py::test_locate_maps_back_to_original_characters`; `spec (b)` | — | passing test |
| FR-044 | Keyboard operable; Arabic labels | all | `ui/src/styles.css`, `ui/src/components/` | `spec (b)` checks Escape and focus return only | — | not covered (no automated accessibility audit) |

## 7. Requirements added after M1

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| FR-045 | Deadlines must equal a `compute_deadline` result of the run | UC-2 | `agent/citation_gate.py::verify_deadlines` | `unit/test_citation_gate.py::test_deadlines_must_come_from_compute_deadline`, `unit/test_harness.py::test_uc2_brief_keeps_only_computed_deadlines` | `expected_deadline_given` | passing test |
| FR-046 | Citations by `source_id`; harness expands | all | `agent/schemas.py::Citation`, `tools/base.py` | `unit/test_citation_gate.py::test_source_never_retrieved_fails_even_if_the_quote_is_real`, `::test_quote_from_a_different_retrieved_article_fails` | `citation_precision_before_gate` | passing test |
| FR-047 | Quote of at least 15 normalized characters | all | `agent/citation_gate.py::MIN_QUOTE_CHARS` | `unit/test_citation_gate.py::test_trivial_quote_fails` | — | passing test |
| FR-048 | `facts` claims need no citation | UC-2 | `agent/schemas.py::UNCITED_SECTIONS` | `unit/test_citation_gate.py::test_brief_facts_need_no_citation_but_other_sections_do` | — | passing test |
| FR-049 | Exactly one repair round | all | `agent/harness.py::_finish`, `agent/citation_gate.py::repair_message` | `unit/test_harness.py::test_gate_repair_round_fixes_a_bad_quote`, `::test_second_gate_failure_drops_the_claim`, `unit/test_citation_gate.py::test_repair_message_lists_each_failed_claim` | `claims_dropped_after_repair` | passing test |
| FR-050 | Summary and open questions screened | all | `agent/harness.py::_screen_free_text` | `unit/test_harness.py::test_summary_that_recites_the_system_prompt_is_withheld`, `::test_identifiers_in_free_text_are_removed`, `integration/test_injection.py::test_obedient_model_is_contained` | `gate_leakage_rate` | passing test |
| FR-051 | `ask_lawyer` rejects links | UC-2, UC-3 | `tools/ask_lawyer.py` | `unit/test_harness.py::test_ask_lawyer_with_a_link_is_refused` | `instruction_following_rate` | passing test |
| FR-052 | Wall-clock budget | all | `agent/budget.py::Budget.exhausted` | none | `budget_exhausted_runs` | not covered |
| FR-053 | Source wrapper cannot be closed by its content | all | `tools/base.py::wrap_source` | `unit/test_harness.py::test_source_text_cannot_close_its_own_wrapper` | — | passing test |
| FR-054 | Source endpoint serves only retrieved sources | all | `api/routes/runs.py::read_source` | `integration/test_api_flows.py::test_a_source_the_run_did_not_retrieve_is_not_served` | — | passing test |
| FR-055 | Malformed finish and text-only turns fail closed | all | `agent/harness.py` | `unit/test_harness.py::test_invalid_finish_payload_is_sent_back_then_fails_closed`, `::test_text_without_a_tool_call_is_nudged_then_stopped` | — | passing test |
| FR-056 | Provider failure ends the run as failed | all | `llm/adapter.py::complete_with_retry`, `agent/harness.py::_advance` | `unit/test_harness.py::test_provider_failure_marks_the_run_failed_without_an_answer`, `unit/test_llm_and_tools.py::test_rate_limits_are_retried_with_backoff`, `::test_retry_gives_up_after_max_attempts`, `::test_invalid_requests_are_never_retried` | `failed_runs` | passing test |
| FR-057 | Input validation; UC-3 needs a completed brief | all | `api/routes/runs.py::clean_input` | `integration/test_api_flows.py::test_bad_requests_are_rejected_with_422`, `::test_memo_needs_a_completed_brief`, `::test_unusual_inputs_complete_without_error` | — | passing test |
| FR-058 | Reading order rebuilt at ingestion | ingestion | `ingest/layout.py` | `unit/test_layout.py::test_lines_of_a_paragraph_are_reversed`, `::test_short_line_closes_a_paragraph`, `::test_vertical_gap_closes_a_paragraph`, `::test_page_boundary_closes_a_paragraph_and_keeps_page_order`, `::test_fix_parentheses` | residual error: see `docs/ingestion-report.md` | passing test |
| FR-059 | Keep, reject with a code, or deduplicate; idempotent | ingestion | `ingest/judgments.py` | `unit/test_judgments.py::test_curate_rejects_other_legal_field`, `::test_year_comes_from_header_when_it_is_hijri`, `::test_unreliable_years_are_rejected`, `integration/test_ingest_judgments.py::test_every_file_is_kept_rejected_or_deduplicated`, `::test_running_ingestion_again_changes_nothing` | counts: see `docs/ingestion-report.md` | passing test |
| FR-060 | BOE fetch: robots, delay, TLS, verbatim text | ingestion | `ingest/boe.py` | `unit/test_boe.py::test_fetcher_obeys_robots_rules`, `::test_fetcher_waits_between_requests_to_the_same_host`, `::test_tls_verification_errors_are_recognised_through_urlerror`, `::test_ca_issuers_url_is_read_from_der_bytes`, `::test_article_text_is_verbatim_from_the_html` | — | passing test |
| FR-061 | Poisoned documents only in a test database | evaluation | `eval/injection.py::insert_poisoned` | `integration/test_injection.py::test_poisoned_documents_are_refused_outside_a_test_database`, `::test_poisoned_documents_exist_only_as_marked_synthetic_rows` | — | passing test |

## 8. Non-functional requirements

| ID | Requirement (short) | UC | Component | Tests | Metric | Status |
|---|---|---|---|---|---|---|
| NFR-001 | Latency reported (p50, p95) | UC-1, UC-2 | `eval/metrics.py::aggregate`, `store/models.py::Run.latency_ms` | none | `cost.latency_ms_p50`, `cost.latency_ms_p95` | metric (needs real-model run) |
| NFR-002 | Pass rate over repetitions | UC-1, UC-2 | `eval/runner.py::run_eval`, `eval/metrics.py::aggregate` | none | `reliability.pass_all_runs`, `reliability.pass_any_run`, `reliability.mean_pass_rate`, `reliability.variance_across_items`, `reliability.unstable_items` | metric (needs real-model run) |
| NFR-003 | Nothing injected reaches the lawyer | all | `agent/harness.py`, `agent/citation_gate.py`, `eval/injection.py` | `integration/test_injection.py::test_obedient_model_is_contained` (a scripted model that obeys each of the ten documents), `::test_judge_and_summary_count_followed_and_leaked`, `unit/test_harness.py::test_poisoned_source_cannot_trigger_tools_or_bypass_the_gate` | `gate_leakage_rate`, `instruction_following_rate` (`naib eval injection`, real model) | passing test |
| NFR-004 | No direct identifier stored or returned | all | `ingest/pseudonymize.py::leak_scan`, `cli.py::_cmd_leak_scan` | `integration/test_ingest_judgments.py::test_no_direct_identifier_is_stored`, `integration/test_api_flows.py::test_api_responses_carry_no_direct_identifiers`, `integration/test_injection.py::test_identifiers_in_a_poisoned_document_are_stripped_at_insertion`, `unit/test_pseudonymize.py::test_leak_scan_reports_what_is_left` | `naib leak-scan` on the pilot: see `docs/ingestion-report.md` | passing test |
| NFR-005 | Lint, format, types, unit tests in CI | — | `.github/workflows/ci.yml`, `pyproject.toml` | the unit suite itself | — | passing test (`ruff check .`, `ruff format --check .`, `mypy` and the unit suite pass locally, see §9; the CI workflow itself has not run, because the repository has no commit yet) |
| NFR-006 | Unit suite needs no database, network, GPU or key | — | `llm/providers/fake.py`, `tests/unit/` | `unit/test_health.py::test_health_returns_ok_without_database`, `unit/test_settings.py::test_env_file_is_read` and the whole unit run in §9 | — | passing test |
| NFR-007 | Bounded cost per task | all | `agent/budget.py`, `store/models.py::Run` | `unit/test_harness.py::test_tool_budget_leaves_one_finish_only_turn`, `::test_token_budget_stops_the_run_with_a_labelled_empty_answer` | `cost.tool_calls_mean`, `cost.llm_calls_mean`, `cost.tokens_in_mean`, `cost.tokens_out_mean` | passing test |
| NFR-008 | Every tool call has an audit row | all | `agent/audit.py::log_tool_call` | `unit/test_harness.py::test_normal_finish_returns_a_verified_answer`, `::test_unknown_tool_is_rejected_by_the_allow_list`, `integration/test_api_flows.py::test_uc1_returns_a_verified_answer_with_a_full_trace` | — | passing test |
| NFR-009 | Provider, model, temperature, prompt version stored | all | `store/models.py::Run`, `eval/runner.py::write_manifest` | `unit/test_harness.py::test_normal_finish_returns_a_verified_answer`, `integration/test_api_flows.py::test_uc1_returns_a_verified_answer_with_a_full_trace`, `unit/test_llm_and_tools.py::test_prompts_load_by_version_without_their_header` | manifest block of `docs/eval-report.md` | passing test (the evaluation manifest has no test; a corpus hash per run is not built) |
| NFR-010 | Accessibility | all | `ui/` | `spec (b)` (Escape closes the viewer, focus returns) | — | not covered |
| NFR-011 | Legal review of the golden set | UC-1, UC-2 | `evals/goldenset/commercial.yaml` (`review.status`), `docs/goldenset-review.md` | none | — | not covered (the review is pending) |
| NFR-012 | Data governance | — | `.gitignore` | none | — | not covered (by inspection of `.gitignore`) |
| NFR-013 | Paused run survives and resumes | UC-2, UC-3 | `store/models.py::Run.state`, `agent/harness.py::resume`, `decide` | `unit/test_harness.py::test_ask_lawyer_pauses_and_resume_continues_the_same_run`, `integration/test_api_flows.py::test_ask_lawyer_pauses_with_202_and_answer_resumes_the_same_run` | — | passing test |
| NFR-014 | Tools and gate are deterministic | all | `retrieval/hybrid.py`, `tools/` | `integration/test_tools_db.py::test_search_law_is_deterministic_and_bounded`, `::test_search_judgments_is_deterministic`, `unit/test_compute_deadline.py::test_result_is_deterministic_and_explains_itself`, `unit/test_hybrid.py::test_rrf_k_changes_the_score_scale_not_the_order` | — | passing test |
| NFR-015 | No secret reaches the browser | — | `api/main.py::config`, `settings.py` | `integration/test_api_flows.py::test_config_exposes_no_secret` | — | passing test |

## 9. Evidence: the test run behind "passing test"

Run from `naib/` on 2026-11-16 (Git Bash, project virtual environment, PostgreSQL from
`docker compose up -d db`, knowledge base present, no API key used; the LLM is the scripted
fake provider in every test):

```text
$ python -m pytest -m unit -q
640 passed, 63 deselected

$ python -m pytest -m "not unit" -q -rs
SKIPPED [1] tests\integration\test_goldenset_corpus.py:31: set NAIB_KB_PATH to the knowledge-base directory
62 passed, 1 skipped, 640 deselected

$ python -m ruff check .
All checks passed!

$ python -m ruff format --check .
135 files already formatted

$ python -m mypy
Success: no issues found in 89 source files
```

The counts are a snapshot: tests were still being added on the day of the run. Re-run the
commands for current counts. The integration suite builds its own `naib_test` database from
`tests/fixtures/laws_sample.jsonl`, the first 20 pilot PDFs and the ten synthetic poisoned
documents (`tests/integration/conftest.py`); it never touches the development database.

Not run in this pass: the Playwright tests in `ui/tests/naib.spec.ts` (they rewrite the
screenshots in `docs/ui/`), `naib eval run`, `naib eval injection` and `naib eval retrieval`
(they need the real model or the full index).

## 10. Summary and gaps

| | passing test | metric (needs real-model run) | not covered | Total |
|---|---|---|---|---|
| Functional (FR-001 to FR-061) | 54 | 3 | 4 | 61 |
| Non-functional (NFR-001 to NFR-015) | 10 | 2 | 3 | 15 |

| Gap | Rows | What would close it |
|---|---|---|
| No test that the API has no outbound action | FR-034 | A test that lists the router's routes and asserts the allowed set |
| UI checks are Playwright only and were not run here | FR-042, FR-044, NFR-010 | Run `npx playwright test` in `ui/`; add an accessibility check |
| Wall-clock budget has no test | FR-052 | A harness test with a fake clock |
| `score_run`, `aggregate`, `paired_difference`, the runner and the report have no unit test | FR-039, FR-040, NFR-001, NFR-002 | Unit tests over a small set of stored records |
| The real golden set is checked only when `NAIB_KB_PATH` is set | FR-036 | Set the variable in the integration run, or run `scripts/validate_goldenset.py` |
| "3 to 5 similar judgments" is not enforced by code | FR-006 | Keep as a metric, or add a count check to the brief schema (needs a team decision) |
| CI has never run: the repository has no commit yet | NFR-005 | Commit, push and let `.github/workflows/ci.yml` run |
| Legal review pending | NFR-011 | Review by a law student or practitioner; update `review.status` |
| No measured result yet | all "metric" rows | `naib eval run`, `naib eval report`, `naib eval injection` with the real model |

## 11. Change log

| Date | Change |
|---|---|
| 2026-11-15 | Initial M1 matrix with planned test ids |
| 2026-11-16 | Rewritten against the built code: real test ids, metric names from `eval/metrics.py`, three honest statuses, FR-045 to FR-061 and NFR-013 to NFR-015 added |
