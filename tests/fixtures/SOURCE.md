# Fixture provenance

## judgment_439493147_page1_excerpt.txt

| Field | Value |
|---|---|
| Source file | `knowledge-base/judgments_pilot/حكم المحكمة التجارية في القضية رقم 439493147 لعام 1443 هـ.pdf` |
| Source sha256 | `1403c70f71b9825cc1c4404cc1c4346a6e9555a98fb181f1167757aa73ad5311` |
| Extraction | `pypdf 7.1.0`, `PdfReader(...).pages[0].extract_text()` |
| Lines kept | 1-8, 11, 14, 17 of the raw extraction (1-based) |
| Content | Header block (المعرف، التصنيف، المجال القانوني، المجال الفرعي، الجهة المصدرة، السنة، الوصف), the `النص الكامل` label, one generic procedural sentence, and the `منطوق الحكم` line |
| Excluded on purpose | The party blocks (المدعي / المدعى عليه) and the court summary, which contain real company names |

The excerpt is byte-for-byte the extraction output: 379 characters, 269 of them Arabic
presentation forms (U+FB50-U+FEFF). Do not edit it by hand and do not "fix" the RTL line
order; both defects are the point of the fixture.

Regenerate with the same PDF and the same line indices if the source ever changes.

## laws_sample.jsonl

Real article chunks copied unchanged (whole JSONL lines) from
`knowledge-base/laws/commercial_laws.jsonl` and `commercial_laws_additions.jsonl`:

| Law | Articles |
|---|---|
| نظام المحاكم التجارية (fetched from laws.boe.gov.sa) | 1 to 40 |
| نظام الأوراق التجارية | 85 to 95, 116 to 120 |
| نظام الشركات (in force) | 1 to 5 |
| نظام الشركات القديم (superseded) | 1 to 5 |

Used by the integration tests to fill the `naib_test` database. Regenerate by filtering the
two JSONL files on law name and the article number parsed from each chunk heading.

## boe_sample.html

A trimmed fragment of the Commercial Courts Law page on laws.boe.gov.sa; provenance is in the
comment at the top of `tests/unit/test_boe.py`.

## Text quoted inside unit tests

`tests/unit/test_citation_gate.py` and `tests/unit/test_harness.py` quote the first paragraph
of articles 30 and 31 of نظام المحاكم التجارية exactly as stored (including the published
spelling "وكليه"). All party, company and person names in `tests/unit/test_pseudonymize.py`
and `tests/unit/test_judgments.py` are invented for the tests.

## Judgment PDFs

No judgment PDF is committed. `tests/integration/test_ingest_judgments.py` reads the first 20
files of `knowledge-base/judgments_pilot/` (sorted by name) and is skipped when that folder
is absent.
