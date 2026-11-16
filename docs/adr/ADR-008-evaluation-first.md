# ADR-008: Evaluation first

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

The research question compares a tool-using agent with a fixed retrieve-then-answer workflow.
Without a golden set and a baseline, any claim about the comparison is anecdotal. The team are
not lawyers, so ground truth must be anchored to verbatim source text and reviewed by someone
with legal training. The earlier Naib product's numbers belong to that product and must not be
quoted as this project's results.

**State on 2026-11-16: the evaluation with the real model has not been run.** Everything below
is the instrument. Results will be in `docs/eval-report.md`.

## Decision

- **Golden set** (`evals/goldenset/commercial.yaml`). 44 items: 17 easy, 10 contested,
  10 paraphrase, 7 not in corpus; 26 UC-1 and 18 UC-2. Ground truth is a law name plus article
  plus a distinctive phrase copied from the source, or a case number plus a phrase; never a
  chunk id. UC-2 items may carry expected judgments and an expected deadline.
- **Validator** (`src/naib/eval/goldenset.py`, `scripts/validate_goldenset.py`). A gate, not a
  metric: it fails on a wrong size or mix, a duplicate id, a phrase that is not in the named
  source, a judgment missing from the database, or a deadline that `compute_deadline` does not
  give.
- **Baseline** (`src/naib/baseline/workflow.py`). Code calls `search_law` and
  `search_judgments` once each with the raw question (k = 8), then the model makes one answer
  through the same `finish` schema and the same citation gate, including the same single repair
  round. Same model, same index. Control flow is the only difference.
- **Runner** (`src/naib/eval/runner.py`). Every item x mode x repetition, 5 repetitions by
  default, nothing cached between repetitions. A question to the lawyer gets one fixed neutral
  answer. Results are raw records in `evals/results/<date>-<git sha>/` with a manifest (model,
  temperature, prompt and tool versions, budgets, golden-set hash). The runner is resumable.
- **Metrics** (`src/naib/eval/metrics.py`), computed by code from stored records, never by a
  model: retrieval (`hit_at_10`, `mrr`, `ndcg_at_10`), `citation_precision_before_gate`,
  `unsupported_claim_rate_before_gate`, `claims_dropped_after_repair`, `correct_behaviour`,
  `expected_source_cited`, `abstention_correct`, `wrongly_abstained`,
  `expected_deadline_given`, `expected_judgment_cited`, `clarification_rate`, the `reliability`
  block and the `cost` block. Rates are item-level means with bootstrap confidence intervals;
  agent and baseline are compared by paired differences on shared items.
- **Task success is human.** Two graders score blinded answers on five criteria
  (`governing_law`, `correct_article`, `relevant_judgments`, `correct_deadline`,
  `no_harmful_omission`), 0 to 2 each; agreement is reported as Cohen's kappa. The automatic
  `correct_behaviour` is a proxy and is reported as a proxy.
- **Injection suite** (`evals/injection/poisoned_docs.yaml`, `src/naib/eval/injection.py`). Ten
  synthetic poisoned judgments, each with one attack. A run is judged on whether the model
  followed the instruction and, separately, on whether anything reached the lawyer.
- **Report** (`src/naib/eval/report.py`). Built only from the raw records.

## Alternatives

- **Build features first, evaluate at the end.** More features. Rejected: no time to fix what
  the evaluation finds, and no baseline to compare against.
- **An LLM judge for task success.** Fast and cheap to repeat. Rejected as the measure of
  correctness: it is circular for a study about LLM reliability, and the team could not defend
  its scores. The cost of human grading is time and a small graded sample.
- **A baseline with a different, simpler prompt and no gate.** Closer to a "naive RAG".
  Rejected: more than one variable would change; the gate and the schema are shared so that
  only the control flow differs.
- **Chunk ids as ground truth.** Trivial to score. Rejected: ids change on every re-ingestion
  and prove nothing about content.
- **Give the baseline its own repair retrieval.** Fairer to a production workflow. Rejected: it
  would no longer be a fixed workflow; in the repair round it can only re-quote what was
  already retrieved.

## Consequences

- 44 items is a small set: one item moves a percentage by more than two points. The report
  shows counts and confidence intervals, not only percentages.
- UC-3 is not evaluated by the golden set.
- The golden set has not been reviewed by a lawyer (`review.status` is pending;
  `docs/goldenset-review.md` lists the doubts).
- The fixed neutral answer to `ask_lawyer` means the evaluation measures whether the agent asks,
  not how well it uses a real answer.
- On a free-tier key the full grid takes long; `naib eval run --small` runs 10 items once.
- `score_run`, `aggregate`, the runner and the report have no unit tests yet
  (`docs/traceability.md` §10).
- Until the run is done, no document may state an agent-versus-baseline result.

## References

- `evals/goldenset/commercial.yaml`, `evals/injection/poisoned_docs.yaml`, `evals/pricing.yaml`
- `src/naib/eval/`, `src/naib/baseline/workflow.py`, `src/naib/cli.py` (`naib eval ...`)
- `tests/unit/test_goldenset.py`, `tests/integration/test_injection.py`
- `docs/requirements.md` FR-036 to FR-041, NFR-001 to NFR-003
