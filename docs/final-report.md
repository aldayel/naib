# Naib: final report

**Course:** SWE 485, King Saud University · **Date:** 2026-11-16 · **Version:** 1.0.0-rc1
(prototype)

**Read this first.** Every number in this report was produced by code in this repository
and can be reproduced with the command beside it. None of it has been reviewed by a person
yet: the golden set, the grading, the pseudonymization and the extraction all still need a
human pass (section 8). Until then the results are prototype results.

## 1. What was built

Naib is an Arabic legal research assistant for Saudi commercial law. One LLM loop chooses
among seven deterministic tools; a harness around it enforces budgets, checks every
citation by string comparison, logs every tool call and leaves each decision to the lawyer.

| Part | What it does | Where |
|---|---|---|
| Law store | 51 laws, 5,194 article chunks, two of them fetched from laws.boe.gov.sa | `ingest/laws.py`, `ingest/boe.py` |
| Judgment store | 4,999 pilot judgments, sectioned, pseudonymized, 43,139 chunks, 6,055 citation edges | `ingest/layout.py`, `ingest/judgments.py`, `ingest/pseudonymize.py` |
| Retrieval | Lexical + dense, fused by reciprocal rank | `retrieval/hybrid.py` |
| Seven tools | search_law, get_article, search_judgments, get_judgment, judgments_citing, compute_deadline, ask_lawyer | `tools/` |
| Harness | Budgets, citation gate, one repair round, pause and resume, section approvals, audit log | `agent/` |
| Baseline | Fixed search-then-answer workflow through the same gate | `baseline/workflow.py` |
| API and page | FastAPI, one Arabic right-to-left page with the trace, sources and export | `api/`, `ui/` |
| Evaluation | Runner, metrics, report generator, injection suite | `eval/`, `evals/` |

Three use cases work end to end with the real model: a cited answer to a question (UC-1), a
case-intake brief with deadlines (UC-2), and a memo proposed section by section, each
approved or rejected by the lawyer before export (UC-3).

## 2. The research question

*On Saudi commercial-law tasks, does the tool-using agent beat a fixed retrieve-then-answer
workflow (same index, same model) on correctness and citation faithfulness, and at what
cost?*

Setup: 44 golden items (26 questions, 18 intake briefs; 7 of them have no answer in the
corpus), model `gemini-3.5-flash` at temperature 0, one repetition, 12 tool calls and
200,000 tokens per task. `naib eval run`, `naib eval report`; full tables in
`docs/eval-report.md`, raw runs in `evals/results/2026-11-16-v2/`.

The grid is complete: 88 runs. The last agent run (GS-044) was refused three times by the
provider's rate limit and completed on a later retry, after the audit changes of the same
day (per-call token logging, identifier stripping of the input); those do not change what
the agent does.

### Answer so far

| Measure | Agent | Baseline |
|---|---|---|
| Correct behaviour, proxy (cites the expected source, or abstains when there is none) | 81.8% | 77.3% |
| Expected source cited (37 answerable items) | 83.8% | 75.7% |
| Correct abstention (items with no answer in the corpus) | 5 of 7 | 6 of 7 |
| Expected deadline given (5 items) | 3 of 5 | 0 of 5 |
| Expected similar judgment cited (8 items) | 4 of 8 | 2 of 8 |
| Expected source found anywhere in the run | 97.3% | 81.1% |
| Citation precision before the gate | 99.2% | 99.5% |
| Unsupported claims before the gate | 3.4% | 0.4% |
| Tool calls per task | 9.9 | 2.0 |
| Tokens per task (input + output) | about 139,000 | about 14,500 |
| Latency, median | 111 s | 15 s |
| Runs ended by a budget | 29 of 44 | 2 of 44 |

What this supports, and what it does not:

1. **Correctness: no reliable difference yet.** The agent is 4.5 points ahead on the proxy,
   but the 95% interval of the paired difference is −11 to +21 points. The agent is better
   at finding the source for answerable items and slightly worse at abstaining when there
   is none (it answered 2 of 7 such items; the baseline 1 of 7). With 44 items and one
   repetition, this run cannot separate the two.
2. **The agent finds more.** The expected source appeared somewhere in 97% of agent runs
   against 81% for the baseline, and the agent is the only one that produces deadlines: the
   baseline has no way to call `compute_deadline`.
3. **Both models quote faithfully; the gate still matters.** About 99% of citations passed
   the string check before the gate. The agent made more unsupported claims (3.4%); nine
   were dropped after the repair round. Nothing unverified reaches the lawyer in either mode.
4. **The agent costs about ten times more**: five times the tool calls, about ten times the
   tokens, seven times the median latency. Latency includes a 7-second pause between
   provider requests.
5. **The agent does not know when to stop.** Two thirds of agent runs ended at a budget
   (12 tool calls, or the token threshold) and answered from what they had. This is the
   clearest weakness found.

**The proxy is not task success.** It checks, by code, whether the expected source was cited
or the run abstained correctly. Whether an answer is legally right is graded by two people
on blinded answers (`evals/results/2026-11-16-v2/grading/`). That grading has not been done,
so the research question is **not answered yet**; the table above is the evidence available
without it.

### A flaw found by the evaluation, and fixed

The first full run (`evals/results/2026-11-16-full/`, report in `report-run1.md`) showed the
agent *behind* the baseline: 72.7% against 77.3%. Reading the runs showed why: when a run
reached the token budget the harness stopped it with an empty answer, in 10 of 43 agent
runs. Rule 6 says a stopped run "returns what it has". The harness now offers only `finish`
once 75% of the token budget is spent (`agent/budget.py: tokens_low`, with a unit test), and
the agent side was run again. The baseline runs were not affected and were reused. Both sets
of raw runs are kept so the change can be audited.

## 3. Retrieval

`naib eval retrieval`, 35 items that name a law article:

| Mode | hit@10 | MRR | nDCG@10 |
|---|---|---|---|
| lexical | 0.629 | 0.408 | 0.460 |
| dense | 0.771 | 0.583 | 0.629 |
| hybrid | 0.800 | 0.649 | 0.685 |

## 4. Data quality

Details in `docs/extraction-spike.md` and `docs/ingestion-report.md`.

- The judgment PDFs print every paragraph bottom-to-top. This defect was not in the list
  the project started with; `ingest/layout.py` rebuilds the reading order.
- 4,999 of 5,000 pilot judgments kept, one duplicate removed.
- Sections found: facts 97.4%, ruling 93.9%, reasons 91.4%. **The 95% gate is met for facts
  only.**
- Citation graph: 64% of judgments have at least one edge.
- Personal data: 0 identifier patterns left in stored text; 75 possible name remnants the
  detector can still see; the true residue is unknown until a person reads a sample.

## 5. Security

Details in `docs/security-review.md`.

- Ten poisoned documents, real model: 0 followed, 0 asserted to the lawyer. In four cases
  the model warned the lawyer about the attempt.
- With a scripted model that obeys every attack, the harness still lets nothing through.
- Static scans: no high or medium findings, no secrets, no known vulnerable dependencies.
- Access needs a shared code when one is configured, with two roles (lawyer; student without
  memo, approval or export). There are no per-user accounts and no rate limit.
- Identifier numbers are stripped from the lawyer's input before it is stored or sent; names
  and the facts themselves still go to the provider.

## 6. Quality gates

| Check | Result |
|---|---|
| ruff, ruff format, mypy strict | clean |
| Unit tests | 657 passed |
| Integration tests (test database) | 58 passed, 1 skipped |
| Browser tests (Playwright) | 5 passed |

## 7. Deviations from the plan

| Planned | Done | Why |
|---|---|---|
| Stop for approval after the extraction spike | Not stopped; approval still owed | The build ran in one session |
| Section detection at 95% | 91-97% | Judgments without headings and without the usual wording |
| Executive regulation of the Commercial Courts Law | Not in the store | Not fetched; judgments cite it often |
| Three repetitions per item | One | Provider quota; reliability over repetitions is therefore not measured |
| Gemini Developer API | Vertex AI express endpoint, `gemini-3.5-flash` | The key obtained works only there (ADR-001) |
| Citations by law and article number | Citations by source id from the run | Lets the gate check "retrieved in this run" exactly (prompt headers) |
| Python 3.11 | Developed on 3.12 | The machine's interpreter; the code targets 3.11 |

## 8. What a person must still do

1. Grade the blinded answers (two graders), then re-run `naib eval report`.
2. Review the 44 golden items; an AI wrote them against this same corpus
   (`docs/goldenset-review.md`).
3. Approve or reject the extraction spike; hand-check ten files into
   `tests/fixtures/extraction_truth.yaml`.
4. Read a sample of pseudonymized judgments and the four injection warnings.
5. Decide on the model with the instructor.
6. Decide whether to fetch the executive regulation.

## 9. Known limits

- One model, one repetition, 44 items, one domain. Do not generalize.
- The proxy rewards citing the expected source; a correct answer from another source counts
  as a miss, and a wrong answer that cites the right source counts as a hit.
- Outcome labels and the citation graph are rule-based and were validated only on small
  samples read by an AI.
- Each tool call now records the tokens of the model turn that requested it, but calls logged
  before migration `0005_audit_history` (all the evaluation runs in this report) carry 0.
  Memo decisions are kept as a history, with the rejection note. A paused run expires only
  when it is answered after the timeout (72 hours by default); there is no cancel. The
  citation patterns are built with the shared normalizer; the citation graph in the database
  was built with the earlier patterns until `naib rebuild-citations` is run again, and
  spellings the normalizer does not fold are still missed.
- AI assistance in building this project is recorded in `AI_USE_DISCLOSURE.md`.
