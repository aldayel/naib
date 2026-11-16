"""Extract article citations from logical Arabic judgment text.

A citation is kept only when an article number is followed by a named law or
regulation. Contract clauses such as ``المادة 7 من العقد`` are not statutory
citations and are ignored.

Matching runs on NORMALIZED text (``naib.text.normalize.normalize``), and every Arabic
literal in the patterns below is passed through the same function when the module loads.
A judgment that writes ``الماده`` (heh for teh marbuta), ``المادّة`` (with a shadda),
``المــادة`` (with tatweel) or ``نظام الاثبات`` (bare alef) is therefore matched like the
standard spelling.

Offsets: normalization changes the length of a string (NFKC expands presentation forms,
tatweel and diacritics are removed, whitespace runs collapse), so a position in the
normalized text is not a position in the original. We do not use a second, length-preserving
normalizer, because that would be a different function from the one the index and the
citation gate use. Instead ``_normalize_with_offsets`` applies the shared ``normalize`` to the
text one character cluster at a time (a base character with its combining marks) and records
which original characters each normalized character came from. ``matched_text`` and
``char_offset`` are then read from the ORIGINAL text through that record.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache

from naib.ingest.law_names import LAW_NAMES
from naib.text.normalize import normalize

# (normalized name, canonical name), longest first so the most specific name wins.
_LAW_NAMES = tuple(
    sorted(((normalize(name), name) for name in LAW_NAMES), key=lambda pair: -len(pair[0]))
)

_ARTICLE = normalize("مادة")
_ARTICLES_DUAL = normalize("مادتين")
# An attached particle may precede the word (بالمادة، للمادة، والمادة); any other letter right
# before it means a different word. After normalization "اعتماده" contains the letters of
# "مادة", and this guard keeps it from being read as an article.
_NOT_INSIDE_A_WORD = "(?<![ءابتثجحخدذرزسشصضطظعغقمنهيؤئ])"
_PREFIX = rf"{_NOT_INSIDE_A_WORD}(?:{normalize('ال')}|{normalize('لل')})?"
_LAW_WORDS = "|".join(
    normalize(word)
    for word in (
        "نظام",
        "اللائحة",
        "لائحة",
        "النظام",
        "قانون",
        "تنظيم",
        "القواعد",
        "ضوابط",
        "الأدلة",
    )
)
_FROM = normalize("من")

# Digits are ASCII in normalized text.
_NUMERIC_RE = re.compile(rf"{_PREFIX}{_ARTICLE}\s*\(?\s*([0-9]+(?:\s*/\s*[0-9]+)?)\s*\)?")
_DUAL_RE = re.compile(
    rf"{_PREFIX}{_ARTICLES_DUAL}\s*\(?\s*([0-9]+)\s*\)?\s*{normalize('و')}\s*\(?\s*([0-9]+)\s*\)?"
)
_ORDINAL_RE = re.compile(rf"{_PREFIX}{_ARTICLE}\s+([^\.،\n]+?)(?=\s+{_FROM}\s+|\s*$)")
_LAW_RE = re.compile(rf"{_FROM}\s+({_LAW_WORDS})\s+")

_ARTICLE_MARKER_RE = re.compile(rf"{_PREFIX}(?:{_ARTICLE}|{_ARTICLES_DUAL})")
_SAME_LAW = normalize("من ذات النظام")
_ORDINAL_WORDS = {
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
_ORDINALS = {normalize(word): number for word, number in _ORDINAL_WORDS.items()}


@dataclass(frozen=True, order=True)
class Citation:
    article: str
    law: str | None = None


@dataclass(frozen=True)
class _Normalized:
    """Normalized text with, for each of its characters, the original span it came from."""

    text: str
    starts: tuple[int, ...]
    ends: tuple[int, ...]

    def original_span(self, start: int, end: int) -> tuple[int, int]:
        """The span of the original text behind the normalized span ``start:end``."""
        return self.starts[start], self.ends[end - 1]


def _clusters(text: str) -> Iterator[tuple[int, int]]:
    """Spans of one base character followed by its combining marks (diacritics)."""
    start = 0
    for index in range(1, len(text) + 1):
        if index == len(text) or unicodedata.combining(text[index]) == 0:
            yield start, index
            start = index


@lru_cache(maxsize=4096)
def _cluster_form(cluster: str) -> tuple[bool, str, bool]:
    """``normalize`` of one cluster, plus whether it had whitespace before and after.

    ``normalize`` trims its input, so the whitespace it would have kept as one space inside
    a longer text has to be reported separately. Judgment text repeats the same few hundred
    clusters, hence the cache.
    """
    compat = unicodedata.normalize("NFKC", cluster)
    return compat[:1].isspace(), normalize(cluster), compat[-1:].isspace()


def _normalize_with_offsets(text: str) -> _Normalized:
    """``normalize(text)``, built cluster by cluster so every character keeps its origin.

    The result text equals ``normalize(text)`` (tested in tests/unit/test_citations.py).
    """
    chars: list[str] = []
    starts: list[int] = []
    ends: list[int] = []

    def emit(piece: str, start: int, end: int) -> None:
        for char in piece:
            chars.append(char)
            starts.append(start)
            ends.append(end)

    for start, end in _clusters(text):
        space_before, core, space_after = _cluster_form(text[start:end])
        if space_before and chars and chars[-1] != " ":
            emit(" ", start, end)
        emit(core, start, end)
        if core and space_after:
            emit(" ", start, end)
    if chars and chars[-1] == " ":
        chars.pop()
        starts.pop()
        ends.pop()
    return _Normalized("".join(chars), tuple(starts), tuple(ends))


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
    for law_norm, law in _LAW_NAMES:
        if not candidate.startswith(law_norm):
            continue
        end = len(law_norm)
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
    for law_norm, law in _LAW_NAMES:
        for match in re.finditer(re.escape(law_norm), prefix):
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
    number = _ORDINALS.get(word.strip())
    return str(number) if number is not None else None


@dataclass(frozen=True)
class CitationMatch:
    """A citation with the text that matched and where it starts, both in the ORIGINAL text."""

    citation: Citation
    matched_text: str
    char_offset: int


def _resolved_citations(cleaned: str) -> list[tuple[int, int, str, str]]:
    """(start, end, article, law) of each citation; positions are in the normalized text."""
    found: list[tuple[int, int, str, str | None]] = []

    for match in _DUAL_RE.finditer(cleaned):
        law = _law_for(cleaned, match.start(), match.end())
        start, end = match.span()
        found.append((start, end, match.group(1), law))
        found.append((start, end, match.group(2), law))

    for match in _NUMERIC_RE.finditer(cleaned):
        start, end = match.span()
        found.append((start, end, match.group(1).replace(" ", ""), _law_for(cleaned, start, end)))

    for match in _ORDINAL_RE.finditer(cleaned):
        article = _ordinal_to_number(match.group(1))
        if article is not None:
            start, end = match.span()
            found.append((start, end, article, _law_for(cleaned, start, end)))

    found.sort(key=lambda item: item[0])
    resolved: list[tuple[int, int, str, str]] = []
    last_law: str | None = None
    for start, end, article, law in found:
        if law is None and _SAME_LAW in cleaned[start : start + 60]:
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
    cleaned = _normalize_with_offsets(text).text
    return [
        Citation(article=article, law=law) for _, _, article, law in _resolved_citations(cleaned)
    ]


def extract_citation_matches(text: str) -> list[CitationMatch]:
    """Return citations with the matched text and its offset, both taken from ``text`` itself.

    ``text[m.char_offset:].startswith(m.matched_text)`` holds for every match ``m``.
    """
    normalized = _normalize_with_offsets(text)
    matches: list[CitationMatch] = []
    for start, end, article, law in _resolved_citations(normalized.text):
        original_start, original_end = normalized.original_span(start, end)
        matches.append(
            CitationMatch(
                citation=Citation(article=article, law=law),
                matched_text=text[original_start:original_end].rstrip(),
                char_offset=original_start,
            )
        )
    return matches
