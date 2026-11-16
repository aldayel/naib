"""The deterministic citation gate. Nothing reaches the lawyer without passing through it.

For every citation the gate checks, in this order:

a. the ``source_id`` was returned by a tool IN THIS RUN (``source_not_retrieved_in_this_task``);
b. the quote has at least ``MIN_QUOTE_CHARS`` normalized characters (``quote_too_short``);
c. ``normalize(quote)`` is a substring of ``normalize(full source text)``, where the full
   text is read from the database, not from the snippet the model saw
   (``quote_not_found_in_source``).

A claim passes when at least one of its citations passes; its failing citations are dropped.
A claim with no citation fails with ``no_citation``. The gate is a string check: it never
calls a model, and text inside a source cannot influence it, because source text is only
ever the haystack of a substring test.

The gate fails closed. Any unexpected condition (unknown id, missing text) is a failure of
that citation, never a pass.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from naib.agent.schemas import (
    UNCITED_SECTIONS,
    Claim,
    Deadline,
    UnsupportedClaim,
    VerifiedCitation,
    VerifiedClaim,
)
from naib.text.normalize import normalize
from naib.tools.base import SourceRef

MIN_QUOTE_CHARS = 15
_QUOTE_MARKS = " \t\n\"'«»“”‘’()[]"

SOURCE_NOT_RETRIEVED = "source_not_retrieved_in_this_task"
QUOTE_TOO_SHORT = "quote_too_short"
QUOTE_NOT_FOUND = "quote_not_found_in_source"
NO_CITATION = "no_citation"
DEADLINE_NOT_COMPUTED = "deadline_not_from_compute_deadline"

TextFetcher = Callable[[SourceRef], str | None]


@dataclass
class GateReport:
    claims_checked: int = 0
    claims_passed: int = 0
    citations_checked: int = 0
    citations_passed: int = 0
    failures: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "claims_checked": self.claims_checked,
            "claims_passed": self.claims_passed,
            "claims_dropped": self.claims_checked - self.claims_passed,
            "citations_checked": self.citations_checked,
            "citations_passed": self.citations_passed,
            "failures": self.failures,
        }


@dataclass
class GateResult:
    verified: list[VerifiedClaim]
    unsupported: list[UnsupportedClaim]
    deadlines: list[Deadline]
    report: GateReport

    @property
    def failed_claims(self) -> list[dict[str, Any]]:
        return self.report.failures


def clean_quote(quote: str) -> str:
    """Drop quotation marks and spaces the model put around the span."""
    return quote.strip(_QUOTE_MARKS)


def locate(quote: str, text: str) -> tuple[int, int] | None:
    """Find the span of ``quote`` inside ``text`` in ORIGINAL character positions.

    Used only to highlight the quote in the UI. The pass/fail decision is made by the plain
    ``normalize(quote) in normalize(text)`` test in ``check_citation``; this function maps
    that match back to the unnormalized text and may return None for exotic characters.
    """
    target = normalize(quote)
    chars: list[str] = []
    origins: list[int] = []
    for index, char in enumerate(text):
        piece = normalize(char) if not char.isspace() else " "
        if not piece and not unicodedata.category(char).startswith("Z"):
            continue
        for out in piece or " ":
            if out == " " and (not chars or chars[-1] == " "):
                continue
            chars.append(out)
            origins.append(index)
    position = "".join(chars).find(target)
    if position < 0 or not target:
        return None
    return origins[position], origins[position + len(target) - 1] + 1


def check_citation(
    source_id: str,
    quote: str,
    retrieved: Mapping[str, SourceRef],
    fetch_text: TextFetcher,
) -> tuple[VerifiedCitation | None, str | None]:
    """Return (verified citation, None) or (None, failure reason)."""
    ref = retrieved.get(source_id.strip())
    if ref is None:
        return None, SOURCE_NOT_RETRIEVED
    quote = clean_quote(quote)
    quote_norm = normalize(quote)
    if len(quote_norm) < MIN_QUOTE_CHARS:
        return None, QUOTE_TOO_SHORT
    text = fetch_text(ref)
    if not text or quote_norm not in normalize(text):
        return None, QUOTE_NOT_FOUND
    span = locate(quote, text)
    return (
        VerifiedCitation(
            source=ref, quote=quote, start=span[0] if span else None, end=span[1] if span else None
        ),
        None,
    )


def verify_deadlines(
    deadlines: Sequence[Deadline], computed: Sequence[Mapping[str, Any]]
) -> tuple[list[Deadline], list[dict[str, Any]]]:
    """Keep only deadlines whose two dates equal one compute_deadline result of this run."""
    known = {(str(c.get("due_date_hijri")), str(c.get("due_date_gregorian"))) for c in computed}
    kept: list[Deadline] = []
    failures: list[dict[str, Any]] = []
    for deadline in deadlines:
        if (deadline.due_date_hijri.strip(), deadline.due_date_gregorian.strip()) in known:
            kept.append(deadline)
        else:
            failures.append(
                {"claim": None, "text_ar": deadline.label_ar, "reasons": [DEADLINE_NOT_COMPUTED]}
            )
    return kept, failures


def verify_claims(
    claims: Sequence[Claim],
    retrieved: Mapping[str, SourceRef],
    fetch_text: TextFetcher,
    deadlines: Sequence[Deadline] = (),
    computed_deadlines: Sequence[Mapping[str, Any]] = (),
) -> GateResult:
    """Run the gate over all claims of one finish call."""
    report = GateReport()
    verified: list[VerifiedClaim] = []
    unsupported: list[UnsupportedClaim] = []
    for number, claim in enumerate(claims, start=1):
        section = getattr(claim, "section", None)
        report.claims_checked += 1
        if section in UNCITED_SECTIONS and not claim.citations:
            report.claims_passed += 1
            verified.append(
                VerifiedClaim(text_ar=claim.text_ar, section=section, uncited_reason="lawyer_input")
            )
            continue
        passed: list[VerifiedCitation] = []
        reasons: list[str] = [] if claim.citations else [NO_CITATION]
        for citation in claim.citations:
            report.citations_checked += 1
            ok, reason = check_citation(citation.source_id, citation.quote, retrieved, fetch_text)
            if ok is not None:
                report.citations_passed += 1
                passed.append(ok)
            elif reason is not None:
                reasons.append(reason)
        if passed:
            report.claims_passed += 1
            verified.append(VerifiedClaim(text_ar=claim.text_ar, section=section, citations=passed))
        else:
            unique = list(dict.fromkeys(reasons))
            unsupported.append(UnsupportedClaim(text_ar=claim.text_ar, reasons=unique))
            report.failures.append({"claim": number, "text_ar": claim.text_ar, "reasons": unique})
    kept_deadlines, deadline_failures = verify_deadlines(deadlines, computed_deadlines)
    report.failures.extend(deadline_failures)
    return GateResult(verified, unsupported, kept_deadlines, report)


def repair_message(template: str, failures: Sequence[Mapping[str, Any]]) -> str:
    """Fill the R3 repair template with the claims that failed and why."""
    lines = []
    for failure in failures:
        label = f"Claim {failure['claim']}" if failure.get("claim") else "Deadline"
        lines.append(
            f'- {label}: "{failure["text_ar"]}"\n  Problem: {" | ".join(failure["reasons"])}'
        )
    return template.replace("{FAILED_CLAIMS}", "\n".join(lines))
