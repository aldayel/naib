"""Extract article citations from logical Arabic judgment text.

A citation is kept only when an article number is followed by a named law or
regulation. Contract clauses such as ``المادة 7 من العقد`` are not statutory
citations and are ignored.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from naib.ingest.law_names import LAW_NAMES
from naib.text.normalize import normalize

_LAW_NAMES = tuple(sorted(LAW_NAMES, key=len, reverse=True))

_DIGITS = "0-9٠-٩۰-۹"

_NUMERIC_RE = re.compile(rf"(?:ال|لل)?مادة\s*\(?\s*([{_DIGITS}]+(?:\s*/\s*[{_DIGITS}]+)?)\s*\)?")
_DUAL_RE = re.compile(
    rf"(?:ال|لل)?مادتين\s*\(?\s*([{_DIGITS}]+)\s*\)?\s*و\s*\(?\s*([{_DIGITS}]+)\s*\)?"
)
_ORDINAL_RE = re.compile(r"(?:ال|لل)?مادة\s+([^\.،\n]+?)(?=\s+من\s+|\s*$)")
_LAW_RE = re.compile(r"من\s+(نظام|اللائحة|لائحة|النظام|قانون|تنظيم|القواعد|ضوابط|الأدلة)\s+")

_ARTICLE_MARKER_RE = re.compile(r"(?:ال|لل)?ماد(?:ة|تين)")
_ORDINALS = {
    "الاولي": 1,
    "الاول": 1,
    "الثانيه": 2,
    "الثاني": 2,
    "الثالثه": 3,
    "الثالث": 3,
    "الرابعه": 4,
    "الرابع": 4,
    "الخامسه": 5,
    "الخامس": 5,
    "السادسه": 6,
    "السادس": 6,
    "السابعه": 7,
    "السابع": 7,
    "الثامنه": 8,
    "الثامن": 8,
    "التاسعه": 9,
    "التاسع": 9,
    "العاشره": 10,
    "العاشر": 10,
    "الحاديه عشره": 11,
    "الثانيه عشره": 12,
    "الثالثه عشره": 13,
    "الرابعه عشره": 14,
    "الخامسه عشره": 15,
    "السادسه عشره": 16,
    "السابعه عشره": 17,
    "الثامنه عشره": 18,
    "التاسعه عشره": 19,
    "العشرون": 20,
    "الحاديه والعشرون": 21,
    "الثانيه والعشرون": 22,
    "الثالثه والعشرون": 23,
    "الرابعه والعشرون": 24,
    "الخامسه والعشرون": 25,
    "السادسه والعشرون": 26,
    "السابعه والعشرون": 27,
    "الثامنه والعشرون": 28,
    "التاسعه والعشرون": 29,
    "الثلاثون": 30,
    "الثلاثين": 30,
    "الحاديه والثلاثون": 31,
    "الحاديه والثلاثين": 31,
    "الثانيه والثلاثون": 32,
    "الثالثه والثلاثون": 33,
    "الرابعه والثلاثون": 34,
    "الخامسه والثلاثون": 35,
    "السادسه والثلاثون": 36,
    "السابعه والثلاثون": 37,
    "الثامنه والثلاثون": 38,
    "التاسعه والثلاثون": 39,
    "الاربعون": 40,
    "الحاديه والاربعون": 41,
    "الثانيه والاربعون": 42,
    "الثالثه والاربعون": 43,
    "الرابعه والاربعون": 44,
    "الخامسه والاربعون": 45,
    "السادسه والاربعون": 46,
    "السابعه والاربعون": 47,
    "الثامنه والاربعون": 48,
    "التاسعه والاربعون": 49,
    "الخمسون": 50,
    "الستون": 60,
    "السبعون": 70,
    "الثمانون": 80,
    "التسعون": 90,
    "التسعين": 90,
    "تسعين": 90,
    "الثامنه والسبعون": 78,
    "الثامنه والسبعين": 78,
    "المائه": 100,
    "المائتين": 200,
    "الثالثه والاربعون بعد المائتين": 243,
}


@dataclass(frozen=True, order=True)
class Citation:
    article: str
    law: str | None = None


def _clean(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).split())


_SENTENCE_DELIMITERS = (".", "؛", "؟", "!")


def _same_sentence_after(text: str, position: int) -> str:
    tail = text[position : position + 240]
    cuts = [tail.find(delimiter) for delimiter in _SENTENCE_DELIMITERS]
    cuts = [cut for cut in cuts if cut != -1]
    return tail[: min(cuts)] if cuts else tail


def _law_tail(text: str, position: int) -> str:
    tail = _same_sentence_after(text, position)
    next_article = _ARTICLE_MARKER_RE.search(tail)
    if next_article:
        tail = tail[: next_article.start()]
    return tail


def _law_after(text: str, position: int) -> str | None:
    tail = _law_tail(text, position)
    match = _LAW_RE.search(tail)
    if not match:
        return None
    candidate = tail[match.start(1) :]
    for law in _LAW_NAMES:
        if not candidate.startswith(law):
            continue
        end = len(law)
        if end == len(candidate) or not candidate[end].isalpha():
            return law
    return None


def _law_phrase_after(text: str, position: int) -> bool:
    return _LAW_RE.search(_law_tail(text, position)) is not None


def _law_before(text: str, position: int) -> str | None:
    prefix = text[max(0, position - 120) : position]
    cuts = [prefix.rfind(delimiter) for delimiter in _SENTENCE_DELIMITERS]
    cuts = [cut for cut in cuts if cut != -1]
    if cuts:
        prefix = prefix[max(cuts) + 1 :]

    matches: list[tuple[int, int, str]] = []
    for law in _LAW_NAMES:
        for match in re.finditer(re.escape(law), prefix):
            end = match.end()
            if end < len(prefix) and prefix[end].isalpha():
                continue
            matches.append((match.start(), end, law))

    filtered = [
        match
        for match in matches
        if not any(
            match[0] >= other[0]
            and match[1] <= other[1]
            and (match[0], match[1]) != (other[0], other[1])
            for other in matches
        )
    ]
    if not filtered:
        return None
    return max(filtered, key=lambda match: match[0])[2]


def _law_for(text: str, start: int, end: int) -> str | None:
    law = _law_after(text, end)
    if law is None and not _law_phrase_after(text, end):
        law = _law_before(text, start)
    return law


def _ordinal_to_number(word: str) -> str | None:
    return str(_ORDINALS[normalize(word)]) if normalize(word) in _ORDINALS else None


@dataclass(frozen=True)
class CitationMatch:
    citation: Citation
    matched_text: str
    char_offset: int


def _resolved_citations(cleaned: str) -> list[tuple[int, int, str, str]]:
    found: list[tuple[int, int, str, str | None]] = []

    for match in _DUAL_RE.finditer(cleaned):
        law = _law_for(cleaned, match.start(), match.end())
        start, end = match.span()
        found.append((start, end, normalize(match.group(1)), law))
        found.append((start, end, normalize(match.group(2)), law))

    for match in _NUMERIC_RE.finditer(cleaned):
        start, end = match.span()
        found.append(
            (
                start,
                end,
                normalize(match.group(1).replace(" ", "")),
                _law_for(cleaned, start, end),
            )
        )

    for match in _ORDINAL_RE.finditer(cleaned):
        article = _ordinal_to_number(match.group(1))
        if article is not None:
            start, end = match.span()
            found.append((start, end, article, _law_for(cleaned, start, end)))

    found.sort(key=lambda item: item[0])
    resolved: list[tuple[int, int, str, str]] = []
    last_law: str | None = None
    for start, end, article, law in found:
        if law is None and "من ذات النظام" in cleaned[start : start + 60]:
            law = last_law
        if law is None:
            continue
        if any(existing[2] == article and existing[3] == law for existing in resolved):
            continue
        resolved.append((start, end, article, law))
        last_law = law
    return resolved


def extract_citations(text: str) -> list[Citation]:
    """Return unique statutory article citations in occurrence order."""
    cleaned = _clean(text)
    return [
        Citation(article=article, law=law) for _, _, article, law in _resolved_citations(cleaned)
    ]


def extract_citation_matches(text: str) -> list[CitationMatch]:
    """Return citations with the exact matched text and its offset in the cleaned text."""
    cleaned = _clean(text)
    return [
        CitationMatch(
            citation=Citation(article=article, law=law),
            matched_text=cleaned[start:end],
            char_offset=start,
        )
        for start, end, article, law in _resolved_citations(cleaned)
    ]
