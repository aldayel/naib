"""Rebuild the logical reading order of a judgment PDF.

Verified defect of the source PDFs (see docs/extraction-spike.md): the generator wrapped
every paragraph from its END. On the page, the last line of a paragraph is printed first and
the first line is printed last, usually as a short, right-aligned leftover line. Reading the
page top to bottom therefore yields every paragraph backwards, line by line.

This module undoes that:

1. ``extract_visual_lines`` returns each printed line with its position.
2. ``split_document`` cuts the page flow into header, summary (الوصف) and body (النص الكامل).
3. ``logical_paragraphs`` groups visual lines into paragraphs and reverses each group.

A paragraph ends, in visual order, at (a) an exact section heading, (b) a vertical gap, or
(c) a short line, which is the leftover first line of the paragraph above it. When a
paragraph's first line happens to fill the full width, rule (c) misses the boundary and two
neighbouring paragraphs come out swapped but internally intact. That residual error is
measured in the extraction report; it does not corrupt any sentence inside a paragraph.
"""

from __future__ import annotations

import itertools
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf

from naib.ingest.extract import _line_text
from naib.ingest.sections import heading_key

_ARABIC_THEN_DIGIT = re.compile(r"(?<=[ء-ي])(?=[0-9٠-٩])")
_DIGIT_THEN_ARABIC = re.compile(r"(?<=[0-9٠-٩])(?=[ء-ي])")
_PAGE_NUMBER = re.compile(r"^[0-9٠-٩]{1,3}$")

# A line whose right-to-left text stops this far (in points) before the left margin is the
# leftover first line of a paragraph. Chosen from the indent histogram in the spike report.
SHORT_LINE_INDENT = 70.0
# A vertical step larger than this multiple of the usual line pitch separates paragraphs.
GAP_FACTOR = 1.4


@dataclass(frozen=True)
class VisualLine:
    page: int
    y0: float
    x0: float
    x1: float
    text: str


@dataclass(frozen=True)
class DocumentParts:
    title: str
    header: tuple[VisualLine, ...]
    summary: tuple[VisualLine, ...]
    body: tuple[VisualLine, ...]
    has_full_text_heading: bool


def fix_parentheses(text: str) -> str:
    """Swap parenthesis pairs that were mirrored by the RTL layout: ``)نص(`` -> ``(نص)``.

    Properly ordered pairs such as ``(58/1)`` are left alone. A closing parenthesis with no
    opener before it starts a mirrored pair, which ends at the next opening parenthesis.
    """
    chars = list(text)
    depth = 0
    pending: int | None = None
    for index, char in enumerate(chars):
        if char == "(":
            if pending is not None and depth == 0:
                chars[pending], chars[index] = "(", ")"
                pending = None
            else:
                depth += 1
        elif char == ")":
            if depth > 0:
                depth -= 1
            elif pending is None:
                pending = index
    return "".join(chars)


def clean_line(text: str) -> str:
    """Repair one extracted line: mirrored parentheses and digits glued to Arabic words."""
    text = fix_parentheses(text)
    text = _ARABIC_THEN_DIGIT.sub(" ", text)
    text = _DIGIT_THEN_ARABIC.sub(" ", text)
    return " ".join(text.split())


def extract_visual_lines(path: Path) -> list[VisualLine]:
    """Return every printed line, top to bottom, with page number and horizontal extent."""
    document: Any = pymupdf.open(path)  # type: ignore[no-untyped-call]
    lines: list[VisualLine] = []
    for page_number, page in enumerate(document):
        height = float(page.rect.height)
        page_lines: list[VisualLine] = []
        for block in page.get_text("rawdict")["blocks"]:
            for line in block.get("lines", ()):
                text = clean_line(_line_text(line))
                if not text:
                    continue
                x0, y0, x1, _y1 = line["bbox"]
                if _PAGE_NUMBER.match(text) and y0 > 0.93 * height:
                    continue
                page_lines.append(VisualLine(page_number, float(y0), float(x0), float(x1), text))
        page_lines.sort(key=lambda item: (round(item.y0, 1), -item.x1))
        lines.extend(page_lines)
    document.close()
    return lines


def split_document(lines: Sequence[VisualLine]) -> DocumentParts:
    """Cut the visual flow into title, header fields, summary and body."""
    keys = [heading_key(line.text) for line in lines]
    summary_at = keys.index("summary") if "summary" in keys else None
    full_at = keys.index("full_text") if "full_text" in keys else None
    title = lines[0].text if lines else ""
    header_end = summary_at if summary_at is not None else (full_at if full_at is not None else 0)
    header = tuple(lines[1:header_end]) if header_end else ()
    if full_at is None:
        start = summary_at + 1 if summary_at is not None else header_end
        return DocumentParts(title, header, (), tuple(lines[start:]), False)
    summary_start = summary_at + 1 if summary_at is not None and summary_at < full_at else full_at
    return DocumentParts(
        title, header, tuple(lines[summary_start:full_at]), tuple(lines[full_at + 1 :]), True
    )


def _line_pitch(lines: Sequence[VisualLine]) -> float:
    steps = [
        b.y0 - a.y0
        for a, b in itertools.pairwise(lines)
        if a.page == b.page and 4.0 < b.y0 - a.y0 < 40.0
    ]
    return statistics.median(steps) if steps else 17.0


def _left_margin(lines: Sequence[VisualLine]) -> float:
    edges = sorted(line.x0 for line in lines)
    return edges[len(edges) // 10] if edges else 0.0


def group_paragraphs(lines: Sequence[VisualLine]) -> list[list[VisualLine]]:
    """Group visual lines into paragraphs (still in visual, i.e. reversed, line order)."""
    if not lines:
        return []
    pitch = _line_pitch(lines)
    left = _left_margin(lines)
    groups: list[list[VisualLine]] = [[lines[0]]]
    for previous, current in itertools.pairwise(lines):
        same_page = previous.page == current.page
        same_row = same_page and abs(current.y0 - previous.y0) < 4.0
        # The generator re-wraps what is left of a paragraph on every new page, so a page
        # boundary always closes the group (the two halves stay in forward order).
        gap = not same_page or current.y0 - previous.y0 > GAP_FACTOR * pitch
        heading = heading_key(previous.text) is not None or heading_key(current.text) is not None
        short = previous.x0 - left > SHORT_LINE_INDENT
        if not same_row and (gap or heading or short):
            groups.append([current])
        else:
            groups[-1].append(current)
    return groups


def logical_paragraphs(lines: Sequence[VisualLine]) -> list[str]:
    """Return paragraphs in reading order: each group's lines reversed and joined."""
    paragraphs: list[str] = []
    for group in group_paragraphs(lines):
        text = " ".join(line.text for line in reversed(group))
        if paragraphs and paragraphs[-1] == text:
            continue  # some layouts print the same paragraph twice in a row
        paragraphs.append(text)
    return paragraphs
