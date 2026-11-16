# Ingestion report (P3 laws, P4 judgments)

**Date:** 2026-11-16 · **Corpus:** 49 + 2 laws, 5,000 pilot judgments · **Status:** measured;
no number here has been checked by a person yet

All numbers come from the development database after the final pilot run of this date.
Commands are given with each table so they can be reproduced.

## 1. Laws

| | Count |
|---|---|
| Article chunks from `knowledge-base/laws/commercial_laws.jsonl` (49 laws) | 5,067 |
| Chunks fetched from laws.boe.gov.sa (`commercial_laws_additions.jsonl`) | 127 |
| Rows in `law_articles`, all embedded | 5,194 |

Fetched laws: نظام المحاكم التجارية (96 articles and the preamble) and نظام ضمان الحقوق
بالأموال المنقولة (29 articles and the preamble). The fetcher obeys robots.txt, waits 10
seconds between requests and keeps TLS verification on (ADR-010).

**Gap that remains:** the executive regulation of the Commercial Courts Law
(اللائحة التنفيذية لنظام المحاكم التجارية) was not fetched and is not in the store. Judgments
cite it often (section 5), so `judgments_citing` can list those judgments, but `get_article`
answers "not found" for the regulation's text.

## 2. Retrieval on the golden set (35 items that name a law article)

`naib eval retrieval`

| Mode | hit@10 | MRR | nDCG@10 |
|---|---|---|---|
| lexical (Postgres full text, article prefixes stripped, IDF-weighted) | 0.629 | 0.408 | 0.460 |
| dense (multilingual-e5-large) | 0.771 | 0.583 | 0.629 |
| hybrid (reciprocal rank fusion, k=60) | **0.800** | **0.649** | **0.685** |

Hybrid is the default. The golden set was written by an AI agent against this same store,
so these figures are optimistic until a person reviews the items (`docs/goldenset-review.md`).

## 3. Judgments: what was kept

`naib ingest judgments --source pilot`, log in `logs/ingest_pilot.log`

| | Count |
|---|---|
| PDF files read | 5,000 |
| Kept | 4,999 |
| Rejected by curation | 0 |
| Removed as duplicates (same case number and year) | 1 |
| Section texts stored (`judgment_texts`) | 19,131 |
| Chunks stored and embedded (`judgment_sections`) | 43,139 |

Year (from the header field السنة, or the Hijri year in the printed title when the header
holds a Gregorian year): 1444 AH 2,983 · 1443 AH 1,918 · 1445 AH 52 · 1439-1442 AH 43 ·
older 3. The pilot manifest describes the set as 1443-1444; 98 judgments carry another year
in their own header, and the header is treated as the truth.

Instance: first instance 4,818 · appeal 181.

### Sections

| Section | Judgments that have it | Share of 4,999 |
|---|---|---|
| summary (الوصف) | 4,999 | 100% |
| facts | 4,867 | 97.4% |
| reasons | 4,570 | 91.4% |
| ruling | 4,695 | 93.9% |

Found by explicit headings: 3,475 (69.5%). Found by wording markers (fallback): 1,524 (30.5%).

The phase gate asked for 95% section detection. Facts meet it; **reasons (91.4%) and ruling
(93.9%) do not**. A judgment with a missing section is still stored and searchable through
the sections it has; a search restricted to the missing section will not return it.

### Outcome label (rule-based, from the ruling text)

accepted 2,028 · rejected 1,117 · partial 701 · dismissed for jurisdiction 377 · other 160 ·
unknown 616 (12.3%, mostly the judgments with no ruling section). The label is a search
aid; it was not validated against a hand-labelled sample.

## 4. Pseudonymization

`naib leak-scan`

| Check | Result |
|---|---|
| National ID, iqama, phone, IBAN, email patterns in stored judgment text | **0** |
| Same patterns in the audit log and stored answers | **0** |
| Person-name candidates still found by the given-name detector | 75 (in 19,131 texts) |

The first scan after this run found one phone number, written with Arabic-Indic digits
after a redacted identity number. It was removed from the stored row, and `parse_judgment`
now runs the identifier pass a second time on the joined section text.

The 75 name candidates are what the rule-based detector itself can still see; they include
false alarms (ordinary words that are also given names). Names the detector cannot see are
not counted. **A person must read a sample of judgments to estimate the true residue.** The
method is rule-based by design (ADR-009): no model is used, so it can be explained and tested.

## 5. Citation graph

`naib rebuild-citations`

| | Count |
|---|---|
| Edges (judgment → law article) | 6,055 |
| Judgments with at least one edge | 3,176 of 4,999 (63.5%) |
| Edges without an article number | 0 |

Most cited:

| Law | Article | Judgments |
|---|---|---|
| نظام المحاكم التجارية | 16 | 1,056 |
| نظام المحاكم التجارية | 30 | 654 |
| نظام الإثبات | 29 | 425 |
| نظام المرافعات الشرعية | 76 | 198 |
| اللائحة التنفيذية لنظام المحاكم التجارية (not in the store) | 164 | 197 |
| نظام المحاكم التجارية | 78 | 180 |
| اللائحة التنفيذية لنظام المحاكم التجارية (not in the store) | 90 | 113 |
| نظام المحاكم التجارية | 10 | 104 |
| نظام الإثبات | 21 | 98 |
| نظام المرافعات الشرعية | 70 | 94 |

Precision checks, both read by the AI and not by a person:

- Earlier sample of 50 edges read in context: 45 correct. The five errors were of two kinds
  (a paragraph/article pair such as "(3/16)" resolved to the wrong number, and an article
  number that does not exist in the named law). Both rules were then fixed.
- Sample of 50 edges after the fix (`setseed(0.485)`): the article number agrees with the
  matched text in 50 of 50. The law name was **not** re-read in context for this sample.

Recall was not measured. 36.5% of judgments have no edge; some cite no article, others cite
in a wording the regexes miss. The counts above are from the rebuild after the regexes were
moved onto the shared normalizer (spellings such as "الماده" are now matched): 5,966 edges
before, 6,055 after. The "most cited" table and the two precision samples were taken before
that rebuild.

## 6. Tool latency on the full pilot store

`python scripts/measure_tool_latency.py` (30 calls per tool, hybrid mode, RTX 4070)

| Tool | p50 ms | p95 ms |
|---|---|---|
| search_law | 154 | 203 |
| search_judgments | 566 | 740 |
| get_article | 1.7 | 2.5 |
| get_judgment | 2.8 | 4.0 |
| judgments_citing | 7.4 | 17.1 |
| compute_deadline | 0.1 | 0.1 |
| ask_lawyer | under 0.1 | under 0.1 |

## 7. Not done

- **Idempotency on the full pilot** was not re-run after the last change. It is covered by
  an integration test on 20 files (`tests/integration/test_ingest_judgments.py`).
- **Human checks owed:** the extraction-spike approval and the truth file
  (`docs/extraction-spike.md`, section 5), a read of pseudonymized judgments, the citation
  precision sample, the outcome labels.
- **Scale-up** to the full set under `D:\naib-kb` was not attempted; the phase prompts place
  it after the pilot is approved.
