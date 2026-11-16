# ADR-001: One provider-agnostic LLM adapter; Gemini for the prototype

| Field | Value |
|---|---|
| Status | Proposed, pending instructor approval (the adapter is built and in use; the provider choice is what awaits approval) |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team; provider choice pending instructor approval |

## Context

The agent and the baseline must use the same model, or the comparison in the research question
is confounded. The course has not confirmed which LLM providers are approved or whether there is
an API budget (charter §16, question 2). The team has no paid API budget. Provider-specific calls
spread through the harness would make the provider choice a rewrite and would duplicate token
accounting. Tests and the demo fallback must run with no network and no key.

## Decision

One interface is the only way the harness reaches an LLM (`src/naib/llm/adapter.py`):

```text
LLMProvider.complete(messages, tools, max_tokens) -> LLMResponse
```

- Messages and tool declarations are provider-neutral plain dictionaries, so a paused run can be
  stored as JSON and continued later.
- `LLMResponse` carries the text, the tool calls, the token usage, the stop reason and the model
  id. `provider_raw` keeps the provider's own turn when it must be replayed verbatim.
- `complete_with_retry` retries rate-limit and server errors with backoff (at most 5 attempts)
  and never retries a request the provider rejected as invalid.
- Two providers exist in `src/naib/llm/providers/`:
  - `gemini.py` (google-genai SDK). It translates messages and JSON schemas, replays the raw
    model turn because Gemini rejects a conversation whose earlier function calls come back
    without their thought signatures, and paces requests with `LLM_MIN_INTERVAL_SECONDS`.
  - `fake.py`, a scripted provider for tests, the UI tests and the offline demo.
- The provider and model come from `LLM_PROVIDER` and `LLM_MODEL` in `.env`
  (`src/naib/agent/runtime.py::build_provider`). An unknown provider name is a configuration
  error.
- The prototype runs on a Gemini free-tier key. No Anthropic provider is implemented.
- Provider, model id, temperature and prompt version are stored on every run.
- The adapter reports usage; the harness, not the adapter, enforces the budgets.

The third argument is `max_tokens` (the output limit of one call), not a budget object as the
M1 text said: the budget belongs to the harness (`src/naib/agent/budget.py`).

## Alternatives

- **Call the provider SDK directly from the harness.** Less code today. Rejected: it hard-codes
  one provider, makes harness tests need a network or heavy mocking, and would make the baseline
  and the agent depend on provider details in two places.
- **Claude through an Anthropic provider.** A candidate named in `CLAUDE.md`. Not built: the team
  has no paid key, and the adapter makes adding it later a single new file plus adapter tests.
  The trade-off is that all prototype results are for one Gemini model only.
- **A hosted agent framework.** Faster to start. Rejected: it hides the loop, the budget and the
  allow-list, which are the objects of the research question and of the audit.
- **A local open-weight model.** No rate limits and no data leaving the machine. Rejected for
  now: the local GPU is used for embeddings, and Arabic tool-calling quality of a model that
  fits beside the embedder is unproven for this project.

## Consequences

- Swapping the provider is a configuration change plus one provider file; the harness does not
  change.
- Provider differences (tool-call format, schema dialect, token accounting, thought signatures)
  are contained in one module, and each has a unit test in `tests/unit/test_llm_and_tools.py`.
- The fake provider makes the unit suite, the integration suite and the UI tests run offline.
  Its answers are mechanical and say nothing about answer quality.
- Free-tier rate limits make the evaluation slow; the runner is resumable for that reason.
- Text sent to the provider includes retrieved judgment passages. They are pseudonymized at
  ingestion, but the residue measured in `docs/ingestion-report.md` also leaves the machine.
- Update 2026-11-16: the key the team obtained is a Vertex AI express-mode key. The Gemini
  Developer API rejects it, so `GEMINI_USE_VERTEX=true` makes the same provider class talk to
  the Vertex endpoint. Models that answered with this key: `gemini-3.5-flash` (used for the
  evaluation), `gemini-3-flash-preview`, `gemini-3.1-pro-preview`. Listing models is not
  allowed with an API key on that endpoint, so the three were found by trying names.
- Until the instructor approves the provider, the evaluation results are prototype results.

## References

- `src/naib/llm/adapter.py`, `src/naib/llm/providers/gemini.py`, `src/naib/llm/providers/fake.py`
- `src/naib/agent/runtime.py`, `src/naib/settings.py`, `.env.example`
- `docs/charter.md` §9, §16; `docs/requirements.md` FR-056, NFR-009
