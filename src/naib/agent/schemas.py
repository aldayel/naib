"""The final-answer format the model must produce by calling the terminal tool ``finish``.

There is one schema per use case. All three share ``Claim`` and ``Citation``; the citation
gate only ever reads those two, so it treats every use case the same way.

A citation names its source by ``source_id``, the id printed on the ``<source id="...">``
tag of a tool result. The harness expands the id to the full source reference; the model
never writes a source reference itself, so it cannot fabricate one that looks valid.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from naib.tools.base import SourceRef

AnswerType = Literal["answer", "not_found", "needs_clarification"]
BriefSection = Literal["facts", "laws", "precedents", "issues", "deadlines"]

# Brief claims in this section restate the facts the lawyer typed. They have no source in
# the corpus, so the gate does not require a citation for them and labels them as such.
UNCITED_SECTIONS = frozenset({"facts"})

MEMO_SECTIONS: tuple[tuple[str, str], ...] = (
    ("facts", "أولاً: الوقائع"),
    ("legal_basis", "ثانياً: الأسانيد النظامية"),
    ("precedents", "ثالثاً: السوابق القضائية"),
    ("requests", "رابعاً: الطلبات"),
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Citation(_Strict):
    source_id: str = Field(description='The id on the <source id="..."> tag you are quoting.')
    quote: str = Field(description="A short span copied exactly from that source.")


class Claim(_Strict):
    text_ar: str = Field(description="One legal proposition, in formal Arabic.")
    citations: list[Citation] = Field(default_factory=list, max_length=6)


class FinalAnswer(_Strict):
    """UC-1: a grounded research answer."""

    answer_type: AnswerType
    summary_ar: str = Field(description="Direct answer in 1-3 sentences, or what was searched.")
    claims: list[Claim] = Field(default_factory=list, max_length=12)
    open_questions_ar: list[str] = Field(default_factory=list, max_length=8)


class BriefClaim(Claim):
    section: BriefSection = Field(
        description=(
            "facts = الوقائع الجوهرية (from the lawyer, no citation needed); "
            "laws = الأنظمة والمواد المنطبقة; precedents = سوابق قضائية مشابهة; "
            "issues = المسائل القانونية الرئيسة; deadlines = المدد النظامية"
        )
    )


class Deadline(_Strict):
    label_ar: str = Field(description="What the deadline is for.")
    due_date_hijri: str = Field(description="Copied from a compute_deadline result.")
    due_date_gregorian: str = Field(description="Copied from the same compute_deadline result.")


class BriefAnswer(_Strict):
    """UC-2: a case-intake brief. Claims are grouped by ``section``."""

    answer_type: AnswerType
    summary_ar: str
    claims: list[BriefClaim] = Field(default_factory=list, max_length=24)
    deadlines: list[Deadline] = Field(default_factory=list, max_length=6)
    open_questions_ar: list[str] = Field(default_factory=list, max_length=8)


class MemoSectionAnswer(_Strict):
    """UC-3: ONE proposed memo section. Each claim is a paragraph with its citations."""

    answer_type: AnswerType
    summary_ar: str = Field(description="One sentence on what this section argues.")
    claims: list[Claim] = Field(default_factory=list, max_length=10)
    open_questions_ar: list[str] = Field(default_factory=list, max_length=6)


ANSWER_MODELS: dict[str, type[BaseModel]] = {
    "UC-1": FinalAnswer,
    "UC-2": BriefAnswer,
    "UC-3": MemoSectionAnswer,
}

FINISH_DESCRIPTION = (
    "Ends the task with the structured answer. Every claim needs at least one citation: the "
    "source_id of a source retrieved in this task and a short quote copied exactly from it. "
    "Citations are verified by software; unverifiable claims are removed."
)


def finish_schema(use_case: str) -> dict[str, Any]:
    """The LLM-facing declaration of ``finish`` for one use case."""
    parameters = ANSWER_MODELS[use_case].model_json_schema()
    parameters.pop("title", None)
    return {"name": "finish", "description": FINISH_DESCRIPTION, "parameters": parameters}


# ---- what the lawyer receives ------------------------------------------------------------
class VerifiedCitation(BaseModel):
    source: SourceRef
    quote: str
    start: int | None = None  # character span of the quote inside the source text
    end: int | None = None


class VerifiedClaim(BaseModel):
    text_ar: str
    section: str | None = None
    citations: list[VerifiedCitation] = Field(default_factory=list)
    uncited_reason: str | None = None  # set for claims that legitimately carry no citation


class UnsupportedClaim(BaseModel):
    text_ar: str
    reasons: list[str]


class VerifiedAnswer(BaseModel):
    """The only answer shape that leaves the harness. Everything in ``claims`` passed the gate."""

    answer_type: str
    label: str | None = None  # "budget_exhausted" when a budget ended the run
    summary_ar: str
    claims: list[VerifiedClaim] = Field(default_factory=list)
    deadlines: list[Deadline] = Field(default_factory=list)
    open_questions_ar: list[str] = Field(default_factory=list)
    unsupported: list[UnsupportedClaim] = Field(default_factory=list)
    disclaimer: str = "مُعدّ بمساعدة الذكاء الاصطناعي — يتطلب مراجعة المحامي"
