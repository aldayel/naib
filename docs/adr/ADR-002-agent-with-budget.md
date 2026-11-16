# ADR-002: One tool-using agent with hard budgets, not fixed workflows

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

The research question asks whether a tool-using agent beats a fixed retrieve-then-answer
workflow on Saudi commercial-law tasks, and at what cost. If the "agent" were a fixed pipeline
with another name, the answer would be decided by construction. The model must choose its tools,
but a wrong answer has a real blast radius: a lawyer may rely on it. So the rules cannot be left
to the model.

## Decision

One agent loop (`src/naib/agent/harness.py`). On each turn the model sees the conversation and
the tool results so far and returns tool calls. It ends the task by calling the terminal tool
`finish` with a structured answer. The model chooses the tools and their order. The harness
owns everything else:

- **Allow-list.** Only the seven tools in `src/naib/tools/registry.py::TOOLS` run. Arguments
  are validated by each tool's input model before execution.
- **Tool-call budget.** `TOOL_CALL_BUDGET`, at most 12 (the setting cannot be raised above 12).
  Every executed or rejected call counts. When the budget is used up the model gets one more
  turn in which only `finish` is offered, so it can still hand over what it found.
- **Token budget and wall-clock budget.** `TOKEN_BUDGET` and `WALL_CLOCK_BUDGET_SECONDS`,
  checked before every model call. Reaching either ends the run at once.
- **Label.** A run stopped by any budget is completed with `label: "budget_exhausted"` and a
  `stop_reason`.
- **Bounded recovery.** A turn with no tool call is nudged at most twice; a malformed `finish`
  is returned with its problems at most twice; then the run fails closed.
- **State.** The whole run state is stored in `runs.state`, so `ask_lawyer` can pause the run
  and a later request can continue it under the same id.

The baseline is not a mode of the agent's prompt. It is fixed code that calls two tools and
then lets the model call `finish` only (`src/naib/baseline/workflow.py`, ADR-008).

## Alternatives

- **Fixed retrieve-then-answer for everything.** Cheaper and more predictable. Rejected as the
  system under study: it is the baseline, and using it as the agent would answer the research
  question by definition.
- **Plan first, then execute a fixed plan.** Easier to audit than a free loop. Rejected: it
  hides the adaptive tool choice (reading a judgment changes which law to search next), and it
  adds a model call.
- **Multi-agent decomposition.** Could specialise prompts per use case. Rejected: out of scope,
  harder to audit, and the budget would be spread over agents with no single trace.
- **A budget stated only in the prompt.** No harness code. Rejected: the model can ignore it and
  the cost is unbounded. The prompt does state the budget, but as information, not as control.
- **Stop immediately at the twelfth tool call.** Simpler. Rejected: the run would end with
  nothing even when enough was retrieved; one finish-only turn costs one model call and usually
  yields a labelled, verified answer.

## Consequences

- Runs are non-deterministic; the evaluation reports pass rates over repetitions, not one number.
- Tool calls, LLM calls, tokens and latency are stored per run and compared with the baseline.
- The harness must handle unknown tools, bad arguments, text-only turns, malformed answers and
  provider errors; each has a unit test in `tests/unit/test_harness.py`.
- An eighth tool makes `test_allow_list_is_exactly_the_seven_tools` fail; it is a scope decision
  for the whole team.
- The wall-clock budget has no test yet (`docs/traceability.md`, FR-052).

## References

- `src/naib/agent/harness.py`, `src/naib/agent/budget.py`, `src/naib/settings.py`
- `src/naib/tools/registry.py`
- `docs/requirements.md` FR-021 to FR-026, FR-052, FR-055
- ADR-008 for the baseline and the metrics
