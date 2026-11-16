"""Judgment ingestion: curate, rebuild reading order, pseudonymize, section, chunk, link.

Everything here is deterministic and rule-based; no LLM is involved. The pipeline for one PDF
is ``parse_judgment``; ``ingest_judgments`` runs it over many files and stores the results.
A judgment is stored once per ``(case_number, year_ah)`` and once per normalized-text hash.
Every rejected file gets a stable reason code in ``ingest_rejections``.
"""

from __future__ import annotations

import hashlib
import itertools
import re
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from naib.ingest.citations import extract_citation_matches
from naib.ingest.extract import _CHAMBER_ORDINAL, Header, extract_city, parse_header
from naib.ingest.laws import AliasTable
from naib.ingest.layout import (
    DocumentParts,
    extract_visual_lines,
    logical_paragraphs,
    split_document,
)
from naib.ingest.ordinals import parse_article_number
from naib.ingest.pseudonymize import pseudonymize_paragraphs, strip_identifiers
from naib.ingest.sections import heading_key
from naib.store.models import (
    CitationEdge,
    IngestRejection,
    Judgment,
    JudgmentSection,
    JudgmentText,
    LawArticle,
)
from naib.text.normalize import normalize

SECTION_ORDER = ("summary", "facts", "reasons", "ruling")
# multilingual-e5 uses a subword tokenizer. On pilot chunks it produces 1.91 tokens per word
# on average and up to 2.3 (scripts/extraction_spike.py --tokens), so 170 words keeps every
# chunk under 400 tokens.
MAX_CHUNK_WORDS = 170
OVERLAP_WORDS = 30

_TITLE_RE = re.compile(normalize(r"القضية رقم\s*([0-9]+)\s*لعام\s*([0-9]{4})"))
_CIRCUIT_RE = re.compile(
    rf"(?:دائرة\s+الاستئناف(?:\s+التجارية)?|الدائرة(?:\s+التجارية)?)\s+{_CHAMBER_ORDINAL}"
)
_COMMERCIAL_MARKERS = tuple(
    normalize(marker)
    for marker in ("المحكمة التجارية", "الدائرة التجارية", "دائرة الاستئناف التجارية")
)
_RULING_MARKERS = tuple(
    normalize(marker)
    for marker in (
        "حكمت الدائرة",
        "حكمت المحكمة",
        "قررت الدائرة ما يلي",
        "فلهذه الأسباب",
        "لهذه الأسباب",
    )
)
_REASONS_MARKERS = tuple(
    normalize(marker)
    for marker in (
        "ثم أصدرت حكمها هذا لما يلي",
        "وبعد دراسة أوراق القضية",
        "فبناء على ما تقدم",
        "تأسيسا على ما تقدم",
        "بناء على ما تقدم",
        "ولما كانت",
        "ولما كان",
        "فلما كان",
        "لما كانت",
        "لما كان",
        "وحيث إن",
        "وحيث أن",
        "وبما أن",
        "بما أن",
        "وحيث",
        "ولما",
        "وبما",
        "وبعد دراسة",
        "وبعد الاطلاع",
        "وبناء على",
    )
)
_SENTENCE_END = (".", "؛", "؟", ":")


@dataclass(frozen=True)
class CurationDecision:
    keep: bool
    reason_code: str
    detail: str | None = None


@dataclass(frozen=True)
class ChunkSpan:
    text: str
    char_start: int
    char_end: int


@dataclass(frozen=True)
class ParsedJudgment:
    identifier: str | None
    case_number: str
    year_ah: str
    court: str | None
    city: str | None
    circuit: str | None
    instance: str
    outcome: str
    section_source: str
    sections: dict[str, str]
    replacements: dict[str, int]

    @property
    def text_sha256(self) -> str:
        joined = "\n".join(self.sections[key] for key in SECTION_ORDER if key in self.sections)
        return hashlib.sha256(normalize(joined).encode("utf-8")).hexdigest()


@dataclass
class JudgmentIngestStats:
    seen: int = 0
    kept: int = 0
    rejected: int = 0
    deduplicated: int = 0
    sections: int = 0
    citations: int = 0
    rejected_by_reason: dict[str, int] = field(default_factory=dict)
    replacements: dict[str, int] = field(default_factory=dict)


# --- curation --------------------------------------------------------------------------
def curate(header: Header, title: str, body: str) -> CurationDecision:
    """Keep only commercial-field documents from a commercial court or circuit."""
    if not body.strip():
        return CurationDecision(False, "empty_text")
    if header.legal_field is None:
        # Template "البيانات الوصفية" has no المجال القانوني line. It is kept only when the
        # title printed inside the PDF names a commercial court.
        if not any(marker in normalize(title) for marker in _COMMERCIAL_MARKERS):
            return CurationDecision(False, "no_legal_field")
    elif normalize("التجاري") not in normalize(header.legal_field):
        return CurationDecision(False, "non_commercial_field", header.legal_field)
    haystack = normalize(f"{title} {body}")
    if not any(marker in haystack for marker in _COMMERCIAL_MARKERS):
        return CurationDecision(False, "non_commercial_court")
    return CurationDecision(True, "kept")


def case_and_year(title: str, header: Header) -> tuple[str, str] | None:
    """Read the case number from the title and the Hijri year from the header.

    The header field السنة is the source of truth. Some headers carry a Gregorian year
    (2022, 2023); then the Hijri year printed in the title inside the PDF is used. The
    filename is never consulted.
    """
    match = _TITLE_RE.search(normalize(title))
    if match is None:
        return None
    case_number, title_year = match.group(1), match.group(2)
    header_year = header.year if header.year and header.year.isdigit() else None
    if header_year is not None and 1400 <= int(header_year) <= 1460:
        return case_number, header_year
    if 1400 <= int(title_year) <= 1460:
        return case_number, title_year
    return None


# --- outcome ---------------------------------------------------------------------------
def classify_outcome(ruling_text: str) -> str:
    """Map the ruling wording to one outcome label by explicit rules; else ``unknown``."""
    text = normalize(ruling_text)
    if not text:
        return "unknown"

    def has(*phrases: str) -> bool:
        return any(normalize(phrase) in text for phrase in phrases)

    if has("عدم اختصاص", "بعدم الاختصاص", "عدم الاختصاص"):
        return "dismissed_jurisdiction"
    award = has("إلزام", "بأن تدفع", "بأن يدفع", "بثبوت", "فسخ العقد", "بفسخ")
    refusal = has("رفض", "عدم قبول", "صرف النظر", "رد الدعوى", "رد دعوى")
    if award and (refusal or has("جزئي")):
        return "partial"
    if award:
        return "accepted"
    if refusal:
        return "rejected"
    if has("تأييد", "نقض", "شطب", "ترك الخصومة", "انتهاء الخصومة", "إثبات الصلح", "انقضاء"):
        return "other"
    return "unknown"


# --- sections --------------------------------------------------------------------------
def _explicit_sections(paragraphs: Sequence[str]) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current = "facts"
    for paragraph in paragraphs:
        key = heading_key(paragraph)
        if key in ("facts", "reasons", "ruling"):
            current = key
            continue
        sections.setdefault(current, []).append(paragraph)
    return sections


def _first_marker(text_norm: str, markers: Sequence[str], start: int, end: int) -> int | None:
    positions = [text_norm.find(marker, start, end) for marker in markers]
    found = [position for position in positions if position >= 0]
    return min(found) if found else None


def _fallback_sections(paragraphs: Sequence[str]) -> dict[str, list[str]]:
    """Split unlabelled text by wording markers.

    Offsets are found in normalized text, which has the same length as the original only
    approximately, so the split is mapped back by paragraph: a marker inside a paragraph
    splits that paragraph at the same word index.
    """
    words: list[tuple[int, str]] = [
        (index, word) for index, paragraph in enumerate(paragraphs) for word in paragraph.split()
    ]
    norm_words = [normalize(word) for _, word in words]
    text_norm = " ".join(norm_words)
    starts: list[int] = []
    offset = 0
    for word in norm_words:
        starts.append(offset)
        offset += len(word) + 1

    def word_at(position: int | None) -> int | None:
        if position is None:
            return None
        return max(i for i, start in enumerate(starts) if start <= position)

    ruling_positions = [text_norm.rfind(marker) for marker in _RULING_MARKERS]
    ruling_char = max(ruling_positions) if max(ruling_positions, default=-1) >= 0 else None
    limit = ruling_char if ruling_char is not None else len(text_norm)
    reasons_char = _first_marker(text_norm, _REASONS_MARKERS, int(len(text_norm) * 0.15), limit)
    ruling_word, reasons_word = word_at(ruling_char), word_at(reasons_char)

    bounds = [
        ("facts", 0),
        ("reasons", reasons_word),
        ("ruling", ruling_word),
        ("end", len(words)),
    ]
    present = [(key, at) for key, at in bounds if at is not None]
    sections: dict[str, list[str]] = {}
    for (key, begin), (_next_key, finish) in itertools.pairwise(present):
        by_paragraph: dict[int, list[str]] = {}
        for paragraph_index, word in words[begin:finish]:
            by_paragraph.setdefault(paragraph_index, []).append(word)
        if by_paragraph:
            sections[key] = [" ".join(chunk) for chunk in by_paragraph.values()]
    return sections


def split_sections(body_paragraphs: Sequence[str]) -> tuple[dict[str, list[str]], str]:
    """Return the body sections and how they were found: ``explicit`` or ``fallback``."""
    keys = {heading_key(paragraph) for paragraph in body_paragraphs}
    if keys & {"reasons", "ruling"}:
        sections = _explicit_sections(body_paragraphs)
        if "ruling" not in sections and "reasons" in sections:
            tail = _fallback_sections(sections["reasons"])
            if "ruling" in tail:
                sections["ruling"] = tail["ruling"]
                sections["reasons"] = tail.get("facts", []) + tail.get("reasons", [])
        if "reasons" not in sections and "facts" in sections:
            # A file with a ruling heading but no reasons heading keeps its reasoning at
            # the end of the facts block; the wording markers find where it starts.
            split = _fallback_sections(sections["facts"])
            if "reasons" in split and "facts" in split:
                sections["facts"] = split["facts"]
                sections["reasons"] = split["reasons"] + split.get("ruling", [])
        return sections, "explicit"
    cleaned = [paragraph for paragraph in body_paragraphs if heading_key(paragraph) is None]
    return _fallback_sections(cleaned), "fallback"


# --- chunking --------------------------------------------------------------------------
def chunk_text(
    text: str, max_words: int = MAX_CHUNK_WORDS, overlap_words: int = OVERLAP_WORDS
) -> list[ChunkSpan]:
    """Cut ``text`` into chunks of at most ``max_words`` words that are exact substrings.

    A chunk prefers to end at a paragraph or sentence end. The next chunk starts at the
    previous sentence boundary inside the last ``overlap_words`` words, giving a short
    overlap. ``char_start``/``char_end`` index into ``text`` so quotes can be located.
    """
    words = [(match.start(), match.end()) for match in re.finditer(r"\S+", text)]
    if not words:
        return []

    def is_boundary(index: int) -> bool:
        _start, end = words[index]
        closes_sentence = text[end - 1] in _SENTENCE_END
        closes_paragraph = index + 1 < len(words) and "\n" in text[end : words[index + 1][0]]
        return closes_sentence or closes_paragraph

    chunks: list[ChunkSpan] = []
    begin = 0
    while begin < len(words):
        last = min(begin + max_words, len(words)) - 1
        if last < len(words) - 1:
            for candidate in range(last, max(begin + max_words // 2, begin), -1):
                if is_boundary(candidate):
                    last = candidate
                    break
        chunks.append(
            ChunkSpan(text[words[begin][0] : words[last][1]], words[begin][0], words[last][1])
        )
        if last == len(words) - 1:
            break
        next_begin = last + 1
        for candidate in range(last - 1, max(last - overlap_words, begin), -1):
            if is_boundary(candidate):
                next_begin = candidate + 1
                break
        begin = next_begin
    return chunks


# --- one document ----------------------------------------------------------------------
def _circuit(text: str) -> str | None:
    match = _CIRCUIT_RE.search(text)
    return " ".join(match.group(0).split()) if match else None


def parse_parts(parts: DocumentParts) -> ParsedJudgment | CurationDecision:
    """Turn the visual parts of one PDF into a pseudonymized, sectioned judgment."""
    header = parse_header([line.text for line in parts.header])
    summary = logical_paragraphs(parts.summary)
    body = logical_paragraphs(parts.body)
    decision = curate(header, parts.title, "\n".join(body))
    if not decision.keep:
        return decision
    identity = case_and_year(parts.title, header)
    if identity is None:
        return CurationDecision(False, "missing_case_or_year", parts.title[:120])

    raw_text = [parts.title, *summary, *body]
    city = extract_city(raw_text)
    circuit = _circuit("\n".join(raw_text))
    appeal = normalize("الاستئناف") in normalize(f"{circuit or ''} {' '.join(summary)[:400]}")
    court = "محكمة الاستئناف التجارية" if appeal else "المحكمة التجارية"
    if city:
        court = f"{court} ب{city}"

    clean, counts = pseudonymize_paragraphs([*summary, *body])
    clean_summary, clean_body = clean[: len(summary)], clean[len(summary) :]
    section_paragraphs, source = split_sections(clean_body)
    if clean_summary:
        section_paragraphs["summary"] = clean_summary
    # Second identifier pass on the joined text: a number that only becomes recognisable
    # after the first pass must not reach the store.
    sections = {
        key: strip_identifiers("\n".join(section_paragraphs[key]))
        for key in SECTION_ORDER
        if section_paragraphs.get(key)
    }
    if not set(sections) & {"facts", "reasons", "ruling"}:
        return CurationDecision(False, "no_sections")

    return ParsedJudgment(
        identifier=header.identifier,
        case_number=identity[0],
        year_ah=identity[1],
        court=court,
        city=city,
        circuit=circuit,
        instance="appeal" if appeal else "first_instance",
        outcome=classify_outcome(sections.get("ruling", "")),
        section_source=source,
        sections=sections,
        replacements=counts,
    )


def parse_judgment(path: Path) -> ParsedJudgment | CurationDecision:
    """Run the whole per-document pipeline on one PDF."""
    try:
        lines = extract_visual_lines(path)
    except Exception as error:  # a corrupt PDF must not stop the batch
        return CurationDecision(False, "unreadable_pdf", type(error).__name__)
    if not lines:
        return CurationDecision(False, "empty_text")
    return parse_parts(split_document(lines))


# --- storage ---------------------------------------------------------------------------
def _store_rejection(session: Session, source_file: str, decision: CurationDecision) -> None:
    existing = session.scalars(
        select(IngestRejection).where(IngestRejection.source_file == source_file)
    ).first()
    if existing is None:
        session.add(
            IngestRejection(
                source_file=source_file, reason_code=decision.reason_code, detail=decision.detail
            )
        )
    else:
        existing.reason_code, existing.detail = decision.reason_code, decision.detail


_SLASH_PAIR_RE = re.compile(r"([0-9]+)\s*/\s*([0-9]+)")
KnownArticles = dict[str, set[int]]


def article_from_citation(matched_text: str, article: str | None) -> int | None:
    """The article number of one citation.

    Judgments write article and paragraph together in both orders: ``(1/16)`` and
    ``(78/1)`` mean a paragraph of article 16 and of article 78. A paragraph number is
    almost always smaller than its article number, so the larger side is the article.
    """
    pair = _SLASH_PAIR_RE.search(normalize(matched_text))
    if pair is not None:
        return max(int(pair.group(1)), int(pair.group(2)))
    return parse_article_number(article)


def citation_edges_in(
    sections: Mapping[str, str], aliases: AliasTable, known: KnownArticles | None = None
) -> list[CitationEdge]:
    """Extract resolved statutory citations from the reasons and ruling sections.

    ``known`` maps a normalized law name to the article numbers that law has in the store.
    For such a law, a citation of an article that does not exist (a misread number such as
    ``782`` for ``78/2``) is dropped instead of becoming a false edge.
    """
    edges: dict[tuple[str, int | None, int, str], CitationEdge] = {}
    for section in ("reasons", "ruling"):
        for match in extract_citation_matches(sections.get(section, "")):
            if match.citation.law is None:
                continue
            canonical = aliases.resolve(match.citation.law)
            if canonical is None:
                continue
            law_norm = normalize(canonical)
            number = article_from_citation(match.matched_text, match.citation.article)
            if known is not None and law_norm in known and number not in known[law_norm]:
                continue
            key = (law_norm, number, match.char_offset, section)
            edges[key] = CitationEdge(
                law_name=canonical,
                law_name_norm=law_norm,
                article_number=number,
                matched_text=match.matched_text,
                char_offset=match.char_offset,
                section=section,
            )
    return list(edges.values())


def citation_edges(parsed: ParsedJudgment, aliases: AliasTable) -> list[CitationEdge]:
    return citation_edges_in(parsed.sections, aliases)


def known_articles(session: Session) -> KnownArticles:
    """Article numbers per law, from the law store."""
    known: KnownArticles = {}
    rows = session.execute(
        select(LawArticle.law_name_norm, LawArticle.article_number).where(
            LawArticle.article_number.is_not(None)
        )
    )
    for law_norm, number in rows:
        if number is not None:
            known.setdefault(law_norm, set()).add(number)
    return known


def rebuild_citations(session: Session, aliases: AliasTable) -> tuple[int, int]:
    """Recompute the whole citation graph from the stored section texts.

    Returns (judgments processed, edges stored). Use after changing a citation rule or the
    law store; no PDF is read again.
    """
    known = known_articles(session)
    session.execute(delete(CitationEdge))
    judgments = 0
    stored = 0
    for judgment in session.scalars(select(Judgment).order_by(Judgment.id)).yield_per(200):
        sections = {text.section: text.text for text in judgment.texts}
        edges = citation_edges_in(sections, aliases, known)
        for edge in edges:
            edge.judgment_id = judgment.id
            session.add(edge)
        judgments += 1
        stored += len(edges)
    session.commit()
    return judgments, stored


def _store(
    session: Session, parsed: ParsedJudgment, source: str, aliases: AliasTable
) -> tuple[int, int]:
    judgment = Judgment(
        identifier=parsed.identifier,
        case_number=parsed.case_number,
        year_ah=parsed.year_ah,
        court=parsed.court,
        city=parsed.city,
        circuit=parsed.circuit,
        instance=parsed.instance,
        outcome=parsed.outcome,
        section_source=parsed.section_source,
        source_file=source,
        text_sha256=parsed.text_sha256,
    )
    chunks = 0
    for section, text in parsed.sections.items():
        judgment.texts.append(JudgmentText(section=section, text=text))
        for index, chunk in enumerate(chunk_text(text)):
            judgment.sections.append(
                JudgmentSection(
                    section=section,
                    chunk_index=index,
                    text=chunk.text,
                    text_norm=normalize(chunk.text),
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                )
            )
            chunks += 1
    edges = citation_edges(parsed, aliases)
    judgment.citations.extend(edges)
    session.add(judgment)
    return chunks, len(edges)


def _completeness(sections: Iterable[str], length: int) -> tuple[int, int]:
    return (len(set(sections) & {"facts", "reasons", "ruling"}), length)


def ingest_judgments(
    session: Session,
    paths: Iterable[Path],
    aliases: AliasTable,
    *,
    limit: int | None = None,
    progress: Callable[[JudgmentIngestStats], None] | None = None,
) -> JudgmentIngestStats:
    """Ingest judgment PDFs end to end. Running it twice gives the same rows and counts."""
    stats = JudgmentIngestStats()

    def reject(path: Path, decision: CurationDecision) -> None:
        stats.rejected += 1
        code = decision.reason_code
        stats.rejected_by_reason[code] = stats.rejected_by_reason.get(code, 0) + 1
        _store_rejection(session, path.name, decision)

    for path in paths:
        if limit is not None and stats.seen >= limit:
            break
        stats.seen += 1
        parsed = parse_judgment(path)
        if isinstance(parsed, CurationDecision):
            reject(path, parsed)
            continue
        for kind, count in parsed.replacements.items():
            stats.replacements[kind] = stats.replacements.get(kind, 0) + count

        same_case = session.scalars(
            select(Judgment).where(
                Judgment.case_number == parsed.case_number, Judgment.year_ah == parsed.year_ah
            )
        ).first()
        same_text = session.scalars(
            select(Judgment).where(Judgment.text_sha256 == parsed.text_sha256)
        ).first()
        if same_text is not None:
            if same_text.source_file == path.name:
                stats.kept += 1  # second run over the same file: already stored
            else:
                stats.deduplicated += 1
            continue
        if same_case is not None:
            if same_case.source_file != path.name:
                stats.deduplicated += 1
                stored = _completeness(
                    (text.section for text in same_case.texts),
                    sum(len(text.text) for text in same_case.texts),
                )
                new = _completeness(parsed.sections, sum(map(len, parsed.sections.values())))
                if new <= stored:
                    continue
            session.delete(same_case)
            session.flush()

        chunks, edges = _store(session, parsed, path.name, aliases)
        stats.kept += 1 if same_case is None or same_case.source_file == path.name else 0
        stats.sections += chunks
        stats.citations += edges
        if stats.seen % 50 == 0:
            session.commit()
            if progress is not None:
                progress(stats)
    session.commit()
    return stats


def pdf_paths(root: Path) -> Iterator[Path]:
    yield from sorted(root.rglob("*.pdf"))


def clear_judgments(session: Session) -> None:
    """Delete every judgment row and rejection; used by tests and full re-ingestion."""
    session.execute(delete(Judgment))
    session.execute(delete(IngestRejection))
    session.commit()
