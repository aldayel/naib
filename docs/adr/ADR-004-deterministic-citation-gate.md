# ADR-004: Deterministic citation gate; citations name sources by `source_id`

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

LLMs fabricate article numbers and case references in fluent Arabic. The project's central
promise is that every legal claim shown to the lawyer can be traced to a source the lawyer can
open. The team are not lawyers, so the runtime cannot rely on a model's judgement about whether a
quote is real, and the audit must show why a claim was kept or removed.

The first design let the model write a free-form source reference (law name and article number,
or case number and section). That left a hole: the model could write a reference that looks
valid, and matching free text to a retrieved source is itself fuzzy.

## Decision

Nothing reaches the lawyer without passing `src/naib/agent/citation_gate.py`.

**Citations name sources by `source_id`.** Every tool returns retrieved text inside
`<source id="...">` tags. The id is `L<row id>` for a law article and
`J<judgment id>:<section>` for a judgment section. A citation in `finish` is
`{source_id, quote}`. The harness keeps the `SourceRef` of every source a tool returned in this
run and expands the id itself. The model never writes a source reference, so it cannot fabricate
one that looks valid.

**The check, per citation, in order:**

1. The `source_id` was returned by a tool in this run (`source_not_retrieved_in_this_task`).
2. The quote has at least 15 normalized characters (`quote_too_short`).
3. `normalize(quote)` is a substring of `normalize(full source text)`
   (`quote_not_found_in_source`). The full text is read from the database, not from the snippet
   the model saw, so a quote from a later part of an article that the model read through
   `get_article` or paging still verifies.

**Claims.** A claim passes when at least one citation passes; failing citations are dropped. A
claim with no citation fails (`no_citation`). The one exception: UC-2 claims in section `facts`
restate the lawyer's own text; they need no citation and are labelled `lawyer_input`.

**Deadlines.** A deadline in an answer is kept only when both of its dates equal one
`compute_deadline` result of the same run (`deadline_not_from_compute_deadline`).

**Repair.** When claims fail, the model gets exactly one repair round
(`prompts/citation_repair.v1.md`). Claims that fail again are moved to `unsupported` with their
reasons. If every claim fails, the answer becomes `not_found` with label
`all_claims_unverified`. Both the first-pass and the final report are stored in
`runs.gate_report`.

**Free text.** The summary and the open questions carry no citation and are not checked by the
gate. The harness screens them: direct identifiers are stripped, and text that reproduces the
system prompt is withheld (`agent/harness.py::_screen_free_text`).

**Two prompt changes** follow from this decision. They are recorded in the header of
`prompts/agent_system.v1.md`, which is otherwise copied from the prompt pack (Part C, R1):

1. FINISH names citations by `source_id`, the id on the `<source>` tag, instead of a free-form
   "source", so the model cannot write a source reference of its own.
2. One sentence was added to FINISH about which finish fields each use case has (the `section`
   field and the `deadlines` list of UC-2).

The gate is a string check. It never calls a model, and text inside a source cannot influence
it, because source text is only ever the haystack of a substring test. It fails closed: an
unknown id or a missing text is a failure, never a pass.

## Alternatives

- **An LLM judge for citations.** Could also judge whether the quote supports the claim.
  Rejected as a gate: non-deterministic, can be talked into a pass by a fluent fake or by an
  injected instruction, and costs a model call per answer.
- **Free-form source reference written by the model** (the first design). Closer to how a
  lawyer writes. Rejected: it needs fuzzy matching of names and numbers, and it lets the model
  invent a reference. The cost of `source_id` is that the model must copy an opaque id exactly;
  a miscopied id fails closed and costs a repair round.
- **Check against the snippet the model saw.** Stricter. Rejected: snippets are truncated at
  700 characters, and paging and `get_article` show more text; the full text of a retrieved
  source is a fairer and still exact haystack.
- **Fuzzy matching of quotes.** Would forgive the residual reading-order errors of ADR-009.
  Rejected: a near-match can hide a changed number or a dropped negation.
- **No repair round.** Cheapest. Rejected: many failures are copy mistakes the model fixes at
  once. More than one round was rejected because it invites rephrasing a claim to keep it.

## Consequences

- The gate proves presence, not relevance. A verified quote can still fail to support the
  claim; that is what the human rubric measures and what the lawyer reviews.
- A claim can pass with a quote from a source that was retrieved for another reason, as long as
  the source was retrieved in this run and the quote is in it.
- Normalization must be identical at indexing, query time and in the gate; there is one function.
- A run can end with fewer claims than the model proposed. That is intended.
- The evaluation reports the first-pass numbers (`citation_precision_before_gate`,
  `unsupported_claim_rate_before_gate`) so the gate does not hide the model's raw behaviour.
- The 15-character minimum and the prompt-disclosure markers are fixed constants, chosen by
  judgement, not tuned on data.

## References

- `src/naib/agent/citation_gate.py`, `src/naib/agent/schemas.py`, `src/naib/agent/audit.py`
- `src/naib/tools/base.py` (`SourceRef`, `wrap_source`, source ids)
- `prompts/agent_system.v1.md`, `prompts/use_cases.v1.md`, `prompts/citation_repair.v1.md`
- `tests/unit/test_citation_gate.py`, `tests/unit/test_harness.py`
- `docs/requirements.md` FR-027 to FR-029, FR-045 to FR-050
