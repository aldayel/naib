# Extraction spike (P4, step 1)

**Date:** 2026-11-16 · **Owner:** ingest owner (to assign) · **Status:** measured; human sign-off still owed

The phase prompt asks for this spike to be read and approved before the pipeline is scaled.
The pipeline was built and run in the same session, so that approval has **not** been given
yet. Read section 5 before relying on the ingested judgments.

Reproduce every number here with:

```text
python scripts/extraction_spike.py --sample 50 --seed 485 --tokens
```

## 1. What is wrong with the PDFs

The master prompt lists three defects (presentation forms, visually reordered lines,
reversed digits). Inspection found a fourth, larger one that the earlier working copy had
missed:

**Every paragraph is printed bottom-to-top.** The generator that produced these PDFs wrapped
each paragraph starting from its end. On the page, the last line of a paragraph comes first
and its first line comes last, usually as a short right-aligned leftover line. Each line
reads correctly on its own; the order of lines inside a paragraph is reversed. A paragraph
that crosses a page is wrapped again on the new page, so a page boundary always ends a
reversed group. Rendering a page to an image and reading it confirms this (the opening
"تتلخص وقائع هذه الدعوى" sits at the bottom of the facts block).

Consequences for a naive extractor: sentences are cut and shuffled at every line end, an
article citation that wraps onto the next line is lost, and a judgment written as a single
paragraph comes out with its ruling first and its facts last.

Three page templates exist in the pilot: a header with المجال القانوني and explicit section
headings; the same header with no headings in the body; and a "البيانات الوصفية" header with
no المجال القانوني line (about one file in ten).

## 2. Strategies compared

| | Strategy | Code |
|---|---|---|
| A | `page.get_text("text")` + NFKC | baseline in `scripts/extraction_spike.py` |
| B | Lines rebuilt from character boxes, LTR runs repaired, parentheses un-mirrored, paragraphs regrouped and reversed | `ingest/extract.py` (line repair), `ingest/layout.py` (reading order) |

Strategy (c), Tesseract OCR, was not run: B reads the text layer, which is complete, and
no file in the sample failed to yield text.

Paragraph grouping in B (`layout.group_paragraphs`): a group ends at an exact section
heading, at a vertical gap larger than 1.4 line pitches, at a page boundary, or after a
short line (one that stops more than 70 pt before the left margin).

## 3. Results on 50 pilot PDFs (seed 485)

| Measure | A: plain text | B: layout pipeline |
|---|---|---|
| Files | 50 | 50 |
| Header: المعرف parsed | 50 | 50 |
| Header: المجال القانوني parsed | 0 | 45 |
| Case number and Hijri year resolved | 1 | 50 |
| Dates with a plausible year | 276 | 397 |
| Dates with an implausible (reversed) year | 124 | 3 |
| Article citations found | 23 | 72 |
| Article citations with a resolved law name | 23 | 72 |

Notes:

- المجال القانوني is 45 of 50 because 5 files use the "البيانات الوصفية" template, which has
  no such line. Those files are kept by the curation rule for that template (title names a
  commercial court).
- The year is the header field السنة when it is a Hijri year; 2022/2023 in that field is
  Gregorian, and then the Hijri year in the title printed inside the PDF is used. The
  filename is never read.
- Citations: B finds three times as many because a citation no longer breaks across a
  reversed line boundary.

Sections found by B:

| Section | Files (of 50) | Share |
|---|---|---|
| summary (الوصف) | 50 | 100% |
| facts | 49 | 98% |
| reasons | 46 | 92% |
| ruling | 48 | 96% |
| all three of facts, reasons, ruling | 44 | 88% |
| found by explicit headings / by wording markers | 37 / 13 | |

Chunking (`judgments.chunk_text`, 170 words, 30 words overlap): 456 chunks from the 50 files,
1.90 e5 tokens per word on average, largest chunk 378 tokens (limit 400).

## 4. Gate

| Gate from the phase prompt | Result | Verdict |
|---|---|---|
| Header year correct on at least 95% | 50 of 50 resolved to a Hijri year in range | met, see caveat |
| Section detection at least 95% | facts 98%, ruling 96%, **reasons 92%** | **not met for reasons** |

Caveat on the year: "resolved and in range" is what the script can check. Whether each year
is the right one was not compared against a hand-read truth file in this session. The
earlier truth file `evals/extraction/pilot_truth.yaml` was produced by an AI agent and is
marked provisional; it has not been verified by a person.

## 5. What a reviewer must decide

1. **Reasons at 92%.** In 4 of 50 files the reasoning could not be separated from the
   facts: files with no headings where none of the wording markers appears. Fallback in
   place: the judgment is still stored with the sections that were found, its
   `section_source` column says `fallback`, and the tools return whatever sections exist.
   A search restricted to `section=reasons` will miss those judgments. Accept this for the
   pilot, or invest in more markers.
2. **Known residual error of the reading-order rule.** When the first line of a paragraph
   happens to fill the full width, the short-line rule cannot see the boundary and two
   neighbouring paragraphs come out swapped (each still intact inside). A paragraph split
   by a page break can leave a word cut in two. Neither was quantified by hand.
3. **Truth file.** Ten files should be read by a person against the PDFs and the result
   recorded in `tests/fixtures/extraction_truth.yaml`, as the phase prompt requires. That
   file does not exist yet.

Full-pilot counts (kept, rejected, deduplicated, citation coverage, pseudonymization
residue) are in `docs/ingestion-report.md`.
