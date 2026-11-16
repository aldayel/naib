# ADR-005: Autonomy and approval mode per use case

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-15; revised 2026-11-16 to match the code |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

The three use cases have different blast radii. UC-1 returns a cited answer and UC-2 a brief;
neither writes or sends anything, so the worst case is that the lawyer reads a wrong answer.
UC-3 produces memo text that could reach a client or a court if misused. The course requires
human oversight and an explicit autonomy level. The lawyer must remain the decision-maker.

## Decision

| Use case | Autonomy | Human control | Output |
|---|---|---|---|
| UC-1 | The agent runs to the end inside a read-only sandbox | The lawyer reads the answer with its trace and gate report and accepts or discards it | Answer on screen, with the disclaimer |
| UC-2 | Same | Same; the agent may pause with `ask_lawyer` | Brief on screen, with the disclaimer |
| UC-3 | One section per step | The lawyer decides on every section before the next one is drafted | DOCX, only after all four sections are approved |

How UC-3 works in the code (`src/naib/agent/harness.py::decide`, `src/naib/api/export.py`):

- A memo starts only from a completed UC-2 run (`brief_run_id`) plus the lawyer's position.
- The memo has four fixed sections: الوقائع, الأسانيد النظامية, السوابق القضائية, الطلبات.
- Each section is drafted by a fresh agent run under the same run id, with its own tool budget,
  and goes through the same citation gate. The agent must retrieve sources again; it cannot
  cite from the brief.
- After each draft the run status is `awaiting_approval`. The lawyer chooses:
  `approved` (keep the draft), `edited` (replace the text with the lawyer's own; marked in the
  export as edited by the lawyer) or `rejected` (redraft the same section with the lawyer's
  note).
- Decisions are stored in the `approvals` table, one row per section holding the latest
  decision.
- `GET /api/runs/{id}/export` returns 409 until every section is approved. The check is in the
  API, not only in the UI button.
- The DOCX carries "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي" in the body and in the
  footer of every page. Every on-screen answer carries the same disclaimer field.

`ask_lawyer` is the second human control: the run pauses, the question is shown as a card, and
the answer resumes the same run. A question or option containing a link is refused, because a
question to the lawyer never needs one and a link would be a phishing channel for injected text.

Nothing is sent, filed or submitted. The API has no outbound action.

## Alternatives

- **Draft the whole memo, then one approval.** Faster for the lawyer. Rejected: one approval
  does not show that each section was read, and a rejected early section would invalidate later
  ones that were drafted on top of it.
- **Approval for UC-1 and UC-2 as well.** Uniform. Rejected: nothing is written or sent there;
  an approval click would add friction and no safety.
- **Approval only in the UI.** Less backend code. Rejected: the export endpoint could then be
  called directly; the block must be a server rule with a durable record.
- **Keep the full decision history.** Better audit of rejections. Not built: `approvals` is
  unique per `(run_id, section_key)`, so a rejection followed by an approval leaves only the
  approval, and the rejection note is passed to the model but not stored in that table. The
  trade-off was a simpler table; it is listed as a known gap.

## Consequences

- UC-3 costs up to four agent runs and four lawyer decisions. That is slow by design.
- There is no lawyer identity: the system is single-user (ADR-006), so `approvals` records what
  was decided and when, not who decided.
- An edited section is exported as the lawyer's text without citations; the lawyer owns it.
- A paused run and a run awaiting approval wait indefinitely; there is no cancel and no timeout.
- UC-3 is not in the golden set; its evidence is tests, not evaluation metrics.

## References

- `src/naib/agent/harness.py` (`start`, `decide`, `resume`), `src/naib/agent/schemas.py::MEMO_SECTIONS`
- `src/naib/api/routes/runs.py`, `src/naib/api/export.py`, `src/naib/tools/ask_lawyer.py`
- `ui/src/components/MemoView.tsx`, `ui/src/components/QuestionCard.tsx`
- `docs/requirements.md` FR-011 to FR-013, FR-020, FR-035, FR-051, FR-057
