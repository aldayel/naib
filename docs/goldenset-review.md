# Golden set v1: review sheet

File: `evals/goldenset/commercial.yaml` (version 1, generated 2026-11-16, 44 items).
Checked by: `python -X utf8 scripts/validate_goldenset.py --kb ../knowledge-base`.

The team are not lawyers. The validator proves only that every quoted phrase really is
in the named article or judgment, that every listed judgment exists, and that every
deadline equals what `compute_deadline` returns. It does **not** prove that the article
is the right legal answer. That is what this sheet asks a law student or practitioner
to confirm.

How to read the table:

- **Confidence** `high`: the article answers the question on its face. `medium`: the
  legal reading needs a practitioner.
- **What must be true**: the one thing a correct answer has to contain.
- Law names: CCL = نظام المحاكم التجارية (1441), MASL = نظام ضمان الحقوق بالأموال
  المنقولة. Both were added to the corpus on 2026-11-16. The **executive regulation of
  the CCL is not in the corpus**.

Mix: 26 UC-1, 18 UC-2; 17 easy, 10 contested, 10 paraphrase, 7 not_in_corpus.
8 UC-2 items list similar judgments, 5 carry a computed deadline.

## All items

| id | use case | difficulty | confidence | what must be true |
|---|---|---|---|---|
| GS-001 | UC-1 | easy | high | Definition of a company from Companies Law art. 2. |
| GS-002 | UC-1 | easy | high | The six particulars of a cheque, Commercial Papers Law art. 91. |
| GS-003 | UC-1 | easy | high | The enforcement instruments listed in Enforcement Law art. 9. |
| GS-004 | UC-1 | easy | high | The agreements excluded from franchise, Franchise Law art. 4. |
| GS-005 | UC-1 | easy | high | Only Saudis may be commercial agents, Commercial Agencies Law art. 1. |
| GS-006 | UC-2 | easy | high | The bankruptcy application goes to the court with the required documents (Bankruptcy Regulation art. 4). |
| GS-007 | UC-2 | easy | high | Financial statements are filed within six months of the year end (Companies Law art. 17). |
| GS-008 | UC-1 | contested | medium | The 15-day objection period of the old Commercial Code art. 531 is repealed and must not be presented as current. |
| GS-009 | UC-1 | contested | medium | Five years for claims on drafts under the old Commercial Code art. 103, not the ten years of Civil Transactions art. 295. |
| GS-010 | UC-2 | contested | medium | Fourteen days from the debtor's announcement to ask for a claim to be listed (Bankruptcy Regulation art. 33). |
| GS-011 | UC-2 | contested | medium | Fifteen days from the conversion decision for the written exit request (Companies Law art. 222). |
| GS-012 | UC-1 | paraphrase | medium | Ninety days from the resolution to bring the nullity claim (Companies Law art. 99). |
| GS-013 | UC-2 | paraphrase | medium | The creditor files with the trustee or the Bankruptcy Commission on the set form; the article fixes no number of days. |
| GS-014 | UC-1 | paraphrase | medium | An individual auditor may serve at most ten consecutive financial years (Companies Regulation art. 6). |
| GS-015 | UC-2 | paraphrase | medium | At least three years on the licence (Expert Rules art. 7). |
| GS-016 | UC-1 | not_in_corpus | high | Abstain: the Labour Law is not in the corpus. |
| GS-017 | UC-1 | not_in_corpus | high | Abstain: no zakat or tax law in the corpus. |
| GS-018 | UC-1 | not_in_corpus | high | Abstain: no criminal law in the corpus. |
| GS-019 | UC-2 | easy | high | Case 109/1444: the request to open liquidation was rejected. |
| GS-020 | UC-2 | easy | high | Case 10096/1443: the claim was not accepted. |
| GS-021 | UC-1 | easy | high | The nine heads of jurisdiction in CCL art. 16, with the m/191 amendment of paragraph 3. |
| GS-022 | UC-1 | contested | medium | Thirty days from the date SET for delivering the copy of the judgment (CCL art. 79(1)), not Sharia Procedure art. 187 or the old Code. |
| GS-023 | UC-1 | paraphrase | medium | A text message to the verified mobile number is a valid notification (CCL art. 10(1)(a)). |
| GS-024 | UC-1 | easy | high | The three conditions of a payment order (CCL art. 67). |
| GS-025 | UC-1 | paraphrase | medium | An approved session record of a settlement is an enforcement instrument (CCL art. 29(2)); no new claim. |
| GS-026 | UC-1 | easy | high | Effectiveness against third parties needs publication or possession (MASL art. 8). |
| GS-027 | UC-1 | contested | medium | Effective security rights rank ahead of other debts, including workers' rights and government dues (MASL art. 20), not Commercial Pledge Law art. 26. |
| GS-028 | UC-1 | paraphrase | medium | The secured party may follow the collateral into any hand when it was sold without consent outside the ordinary course (MASL art. 22). |
| GS-029 | UC-1 | easy | high | Fifteen days to end the publication after the security right ends (MASL art. 17(2)). |
| GS-030 | UC-1 | contested | medium | Six months from the end of the presentation period for recourse on a cheque (Commercial Papers Law art. 116), not the five years of CCL art. 24. |
| GS-031 | UC-1 | paraphrase | medium | Seven days from receipt to rescind an online purchase, product unused, consumer bears the cost (E-Commerce Law art. 13). |
| GS-032 | UC-1 | not_in_corpus | high | Abstain: the list is in the CCL executive regulation, which is not in the corpus. |
| GS-033 | UC-1 | not_in_corpus | high | Abstain: family law (custody) is not in the corpus. |
| GS-034 | UC-1 | not_in_corpus | high | Abstain: the Anti-Cyber Crime Law is not in the corpus. |
| GS-035 | UC-2 | contested | medium | A 60,000-riyal claim against a trader is below the CCL art. 16(2) threshold, so the general court; three judgments dismissed for jurisdiction. |
| GS-036 | UC-2 | easy | high | Raise the arbitration clause before any defence; the court rules the claim may not be heard (Arbitration Law art. 11(1)); four judgments. |
| GS-037 | UC-2 | contested | medium | Five-year bar of CCL art. 24 with its two exceptions; the start date for old rights is an open question; two judgments rejected the plea. |
| GS-038 | UC-2 | contested | medium | Ten days for a jurisdiction ruling (CCL art. 79(2)); due 1448-05-21 / 2026-11-01. |
| GS-039 | UC-2 | paraphrase | medium | A defendant notified in person is treated as present (CCL art. 30(1)); appeal within thirty days; due 1448-05-02 / 2026-10-13. |
| GS-040 | UC-2 | paraphrase | medium | Thirty days from striking-off to ask to proceed (CCL art. 31(1)); due 1448-04-19 / 2026-09-30. |
| GS-041 | UC-2 | easy | high | Grievance against a payment order within fifteen days of notification (CCL art. 71(1)); due 1448-06-07 / 2026-11-17. |
| GS-042 | UC-2 | easy | medium | The original claim within seven days of the urgent ruling (CCL art. 35(1)(a)); due 1448-06-08 / 2026-11-18. |
| GS-043 | UC-2 | easy | medium | Recording testimony is not in the CCL art. 36 list of urgent requests; a pilot judgment refused exactly that. |
| GS-044 | UC-2 | not_in_corpus | high | Abstain: an employment dispute, outside the commercial-law corpus. |

## Items that most need a law student or practitioner

Ordered by how much a wrong reading would distort the evaluation.

1. **GS-035 (jurisdiction threshold).** The Law says 100,000 riyals (art. 16(2)). The
   pilot judgments quote art. 31 of the executive regulation, which says 500,000, and
   the regulation is not in our corpus. Doubt: which figure is in force today, and
   should the expected answer be "the Law says 100,000 and the judgments apply 500,000"?
   The item uses 60,000 so the outcome is the same under both figures. Also: does a
   non-trader suing a trader fall under art. 16(2) at all when the contract is
   commercial only for the defendant?
2. **GS-037 (five-year bar).** Doubt: for a right that arose in 1438, from which date
   do the five years of art. 24 run? Both judgments count from the Law's entry into
   force under art. 36 of the regulation (not in the corpus). We ask the agent to flag
   the start date as an open question; confirm that this is the right expectation and
   that the plea would now succeed or fail.
3. **GS-038, GS-039, GS-040, GS-041, GS-042 (deadlines).** The dates are the exact
   output of `compute_deadline`: the event day is not counted and a last day on Friday,
   Saturday or a recorded holiday moves to the next working day (GS-038 moves from
   Saturday to Sunday). Doubts: (a) is that roll-forward rule correct for commercial
   court periods; (b) the period in art. 79 runs from "the date set for delivering the
   copy", which we treat as the event date; (c) in GS-042 art. 35 says "أيام" while
   art. 34 says "أيام عمل", so we count calendar days; (d) official Eid holiday spans
   are not recorded in `data/holidays.yaml`, which does not affect these five dates but
   limits the tool.
4. **GS-039 (present or default).** Doubt: we changed nothing in the Law's logic, but
   whether a notification counts as "personal" (لشخصه) is left to the regulation by
   art. 30(4). The question states the notification reached him personally; confirm
   that the answer "treated as present, appeal only" is right on those facts.
5. **GS-030 (cheque).** Doubt: after the six months of Commercial Papers Law art. 116,
   can the holder still sue on the underlying debt under the general periods? If yes,
   the expected answer should say so, and CCL art. 24 or Civil Transactions art. 295
   becomes a second acceptable source.
6. **GS-027 (priority).** Doubt: how MASL art. 20 interacts with the ranking of debts
   in the Bankruptcy Law, and whether Commercial Pledge Law art. 26 has any remaining
   effect after its amendment by Royal Decree m/94.
7. **GS-028 (sold collateral).** Doubt: is the sale of a factory's equipment ever "in
   the ordinary course of business" under MASL art. 22(1)? The expected answer assumes
   it is not.
8. **GS-043 (testimony as an urgent request).** Doubt: art. 51 leaves "documenting
   testimony before the claim" to the regulation, so a lawful route may exist outside
   the urgent circuit. One pilot judgment refused the request; confirm that this is the
   general position.
9. **GS-022 and GS-008 (appeal period, old and new).** Doubt: confirm that CCL art. 79
   alone governs appeals from commercial circuits, and that the old Commercial Code
   art. 531 has no remaining effect.
10. **GS-023 (text-message notification).** Doubt: what makes a mobile number
    "verified" (موثق) in practice, and whether such a notification is personal.
11. **GS-040 (similar judgment).** The listed judgment 439443070/1444 applies the other
    branch of art. 31(1) (absent claimant, case decided). No striking-off judgment was
    read in the pilot. Replace it if a closer one is found.
12. **v0 items GS-009 to GS-015.** Their contested and paraphrase readings were written
    by the team and never reviewed. In particular GS-009 relies on the 1350 AH Commercial
    Code, whose remaining force next to the Commercial Papers Law is doubtful.

## Known limits of the set

- Every expected judgment was read in the database text (reasons and ruling), found
  through the citation graph for the expected article. They are examples of similar
  judgments, not a complete list; a brief that cites other relevant judgments is not
  wrong for that reason.
- Pilot judgments date from 1443 and 1444 AH. Some cite laws as they stood then.
- The store's `article_number` field truncates compound ordinals (see the header of the
  YAML file). The set records the ordinal from the article heading.
- In the Commercial Courts Law file, articles 19 and 26 have a heading without the word
  "المادة". The validator matches on "المادة" + ordinal, so no item uses those two
  articles as a source.
