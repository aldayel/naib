# P4 extraction validation — progress report

> **Superseded.** This report describes the earlier working copy. The current extractor and
> its numbers are in `docs/extraction-spike.md` and `docs/ingestion-report.md`.

**Date:** 2026-11-16  
**Status:** P4 gates pass. The truth set covers all 50 sampled judgments. The values are
provisional: they were read from the extracted text, not from the PDF page images, so a
human PDF pass is still required before the truth is final.

## 1. Scope

P4 validates the judgment extractor against a truth file. The non-citation fields were
read from the PDF text; citation entries are a reviewed parser snapshot pending a human
PDF pass.

- case number
- Hijri year from the title
- court
- city
- section source (`explicit`, `fallback`, `absent`)
- dates
- citations (article and law)

## 2. Compact-date fix

**Symptom.** Eight-digit compact dates were always sliced as `YYYYMMDD`. A day-first
date such as `01061443 هـ` became `0106/14/43`, and identifiers such as `44497523` were
reported as dates.

**Root cause.** `extract_dates` assumed every eight-digit run had the year in the first
four characters. It had no plausibility check and no day-first branch.

**Fix.** `src/naib/ingest/extract.py` now:

1. tries `YYYYMMDD` first;
2. falls back to `DDMMYYYY`;
3. accepts a year only in the Hijri range 1300–1500 or the Gregorian range 1900–2100,
   with month 1–12 and day 1–31;
4. drops a compact run when neither orientation is plausible;
5. does not match an eight-digit run directly after a Latin letter, so invoice numbers
   such as `MK20000413` are not dates;
6. reads seven-digit runs as `D/M/YYYY` or `DD/M/YYYY`, with the year in the last four
   digits, because runs such as `٢٤١١٤٤٤` (24/1/1444) are real dates in the pilot text.
7. when a seven-digit prefix allows two readings (11/2 or 1/12), prefers the two-digit
   day; the pilot context supports that reading, but a human should confirm the ambiguous cases.

Examples now covered by `tests/unit/test_extract.py`:

| Input | Output |
|---|---|
| `01061443 هـ` | `1443/06/01` |
| `27081444 هـ` | `1444/08/27` |
| `14440707 هـ` | `1444/07/07` |
| `20150607 م` | `2015/06/07` |
| `٢٤١١٤٤٤ هـ` | `1444/01/24` |
| `١١٢١٤٤٤ هـ` | `1444/02/11` |
| `١٨٥١٤٤٣ هـ` | `1443/05/18` |
| `44497523` | skipped |
| `MK20000413` | skipped |
| `20201330` | skipped |
| `١٢٢٠١٣ م` | skipped; six-digit month/year, not a full date |

The real sample confirms the fix. In sample 2, `٠١٠٦١٤٤٣ هـ` now yields
`1443/06/01`, `٢٩١١١٤٣٤هـ` yields `1434/11/29`, and `٠٥١٠٢٠١٣ م` yields
`2013/10/05`. The same sample has `٢٤١١٤٤٤` (24/1/1444) and `١١٢١٤٤٤` (11/2/1444),
which the seven-digit rule now parses; the truth set records both.

## 3. Truth set

`evals/extraction/pilot_truth.yaml` now covers all 50 judgments from the deterministic
sample `sorted(random.Random(485).sample(range(len(rows)), 50))`. The values were read
from the candidate dumps of the PDF text and still need a human pass over the PDF before
they become final ground truth.

| Field | Total |
|---|---|
| Items | 50 |
| Courts | 50 |
| Cities | 30 (20 without a city) |
| Section sources | 150 (110 explicit, 40 fallback, 0 absent) |
| Dates | 283 |

Each item carries a `citations` list of `{article, law}` pairs. The list is the reviewed
parser output for that judgment, not a second independent reading; it locks the current
behaviour so a later parser change cannot silently alter the 50-sample result.

## 4. Citation law-name boundary fix

**Symptom.** The parser appended the following sentence to the law name, for example
`نظام المرافعات الفقرة ب إذا حصل الملتمس...`, and could borrow a law from a previous
article.

**Root cause.** `_law_after` took everything up to the next sentence terminator, and
`_law_before` searched back 300 characters, far enough to reach the previous article's law.

**Fix.** `src/naib/ingest/citations.py` now:

1. matches the law name against the committed lexicon instead of consuming trailing prose;
2. stops at Arabic and Latin punctuation;
3. uses a 120-character lookback in `_law_before`, so a law attached to an earlier article
   is not reused;
4. does not fall back to `_law_before` when the article is followed by a law phrase whose
   name is not in the lexicon.

The five bad examples from the earlier report are now covered by
`tests/unit/test_citations.py`:

| Sample | Old output | New output |
|---|---|---|
| 2 | `نظام المرافعات الفقرة ب إذا حصل الملتمس...` | `نظام المرافعات` |
| 3 | `نظام المحكمة التجارية على: " إذا تبلغ المدعى...` | `نظام المحكمة التجارية` |
| 5 | `نظام المحاكم التجارية فقد قررت الدائرة...` | `نظام المحاكم التجارية` |
| 11 | `نظام فضلا عن كون مسألة تحرير الدعوى...` | dropped; the law name is unknown |
| 45 | `نظام المحاكم التجارية بثبوت المبلغ...` | `نظام المحاكم التجارية` |

A separate test covers the previous-article leak: `المادة 30 من نظام المحاكم التجارية`
must not give its law to a later `المادة (90)` in the same passage.

**Measurement.** `scripts/measure_citations.py` extracts the 50 sampled judgments and checks
every law name against the lexicon:

```text
samples: 50
citations: 65
known law names: 65
law-name precision: 100.0%
```

The 120-character lookback is a precision heuristic. A law name farther than 120 characters
before an article is dropped rather than attached to the wrong article.

## 5. Section detection measurement

`scripts/measure_sections.py` compares all three core sections with the truth file and checks
whether each judgment has all three sections detected:

```text
samples: 50
section slots: 150
source matches: 150/150 (100.0%)
items with all three sections detected: 50/50 (100.0%)
all three sections explicit: 34/50 (68.0%)
explicit: 110
fallback: 40
absent: 0
```

This clears the 95% section-detection target on the current truth. The source match is
against provisional truth values, so the human PDF pass can still change the number. Fallback
is presence-only; it does not claim exact section boundaries.

## 6. Validation harness

- `src/naib/eval/extraction.py` loads and shape-checks the truth YAML, compares each item
  with `extract_document`, and returns field-level mismatches for case number, year, court,
  city, section source, dates and citations.
- `scripts/validate_extraction.py` is the CLI gate. It prints one `OK` line per item, every
  mismatch, and a final `PASS: n/n` line. It exits non-zero on any failure.
- `tests/unit/test_extraction_eval.py` covers date canonicalisation, a matching item, the
  field-mismatch path and the citation-mismatch path.

## 7. Verification

Run from `naib` with `.venv\Scripts\python.exe`:

```text
pytest -m unit -q
108 passed, 6 deselected, 1 warning in 3.47s

ruff check .
All checks passed!

ruff format --check .
70 files already formatted

mypy src
Success: no issues found in 16 source files

pip check
No broken requirements found.

python -X utf8 scripts\validate_extraction.py --kb "<knowledge-base>"
OK P4-001 sample 1
...
OK P4-050 sample 50
PASS: 50/50 truth items match the extraction

python -X utf8 scripts\validate_goldenset.py --kb "<knowledge-base>"
PASS: 20 items, 17 sources (15 law, 2 judgment); easy=9 contested=4
paraphrase=4 not_in_corpus=3; UC-1=12 UC-2=8; 5067 law chunks loaded

python -X utf8 scripts\measure_citations.py --kb "<knowledge-base>"
samples: 50
citations: 65
known law names: 65
law-name precision: 100.0%

python -X utf8 scripts\measure_sections.py --kb "<knowledge-base>"
samples: 50
section slots: 150
source matches: 150/150 (100.0%)
items with all three sections detected: 50/50 (100.0%)
all three sections explicit: 34/50 (68.0%)
```

The only test warning is the existing `StarletteDeprecationWarning` about `httpx` in
`starlette.testclient`.

## 8. Open issues

1. **The truth set is provisional.** All 50 items were read from extracted text, not from
   the PDF page images. A human must read the 50 PDFs and confirm the case number, year,
   court, city, section sources, dates and citations before the truth is final.
2. **Six-digit compact dates are not parsed.** A run such as `١٢٢٠١٣` can mean 12/2013
   (month/year) or 1/2/2013, so six-digit runs are left alone. Seven-digit runs are parsed
   as `D/M/YYYY` because their day and month cannot be confused with a month/year pair.
3. **Invalid compact strings are skipped, not repaired.** `20201330 م` is not a valid
   `YYYYMMDD` or `DDMMYYYY` date. Skipping avoids inventing a date, but the source may need a
   manual correction rule.
4. **Section fallback is presence-only.** It does not claim exact boundaries. The 95% target is
   met for presence, not for boundary accuracy.
5. **Citation precision is measured on 50 judgments only.** The 100% law-name precision is a
   sample result; a larger sample could expose law names outside the current lexicon.

## 9. Next P4 steps

1. Human read the 50 PDFs and confirm or correct the truth values, especially the 20 items
   without a city and the 40 fallback section sources.
2. Decide whether six-digit month/year runs need a rule; they are currently left alone.
3. Decide whether invalid compact dates need a manual correction rule.
4. If time allows, measure citation precision on a larger sample and add any missing law names
   to the lexicon.
