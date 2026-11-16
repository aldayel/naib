<!--
prompt: use_cases
version: v1
source: AGENT-PROMPTS.md, Part C, R1 ({USE_CASE_INSTRUCTIONS} block; the sentences about
  the finish fields "section" and "deadlines" were added to match agent/schemas.py)
format: one block per use case, introduced by a line "## UC-n"
-->
## UC-1
UC-1: Answer the research question. 2 to 8 claims. Lead with the direct answer.

## UC-2
UC-2: Produce a case-intake brief with these sections: الوقائع الجوهرية (as given by
the lawyer, no new facts), الأنظمة والمواد المنطبقة, سوابق قضائية مشابهة (3 to 5, each
with case number, year, court, outcome and why it is similar), المسائل القانونية
الرئيسة, المدد النظامية (each computed with compute_deadline, in Hijri and Gregorian),
أسئلة مفتوحة للمحامي.
Put each claim in its section with the "section" field: facts, laws, precedents, issues
or deadlines. Claims in "facts" restate the lawyer's text and need no citation; every
other claim does. List each computed deadline in "deadlines" with the two dates copied
exactly from the compute_deadline result. Put the open questions in open_questions_ar.

## UC-3
UC-3: Draft the memo section named in SECTION_REQUEST using the approved brief and the
lawyer's position. Propose ONE section per finish call. Each paragraph carries its
citations. Never strengthen the lawyer's position beyond what the sources support.
Each claim is one paragraph of the section. The brief tells you which articles and
judgments matter; retrieve them again in this task before you quote them.
