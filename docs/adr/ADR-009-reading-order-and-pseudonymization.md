# ADR-009: Geometric reading-order reconstruction and rule-based pseudonymization

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-16 |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

Two properties of the judgment PDFs decide whether the rest of the system can work at all.

**1. Paragraphs are printed backwards.** The generator of the source PDFs wrapped every
paragraph from its end. On the page, the last line of a paragraph is printed first and the first
line is printed last, usually as a short, right-aligned leftover line. Reading a page top to
bottom therefore gives every paragraph backwards, line by line. Each line on its own is intact
(after NFKC and the repair of reversed digit runs), so the text looks plausible at a glance. But
any quote that crosses a line break does not exist in the extracted text in the order a reader
would write it. The citation gate (ADR-004) is an exact substring test, so with this defect left
in, correct quotes would fail and sentences shown to the lawyer would be scrambled. The defect
was found by inspection and is described in `docs/extraction-spike.md`.

**2. Judgments carry real names.** Party blocks, agents, witnesses and judges are named, and
some judgments contain national ID or iqama numbers, phone numbers, IBANs, emails and
commercial-registration numbers. Rule 4 of the project forbids storing them.

Both steps run over thousands of files, must be deterministic and repeatable, and must be
explainable line by line at the defense.

## Decision

### Reading order (`src/naib/ingest/layout.py`)

Rebuild the logical order from page geometry, with no model:

1. `extract_visual_lines` reads every printed line with its page, vertical position and
   horizontal extent (PyMuPDF), repairs mirrored parentheses and digits glued to Arabic words,
   and drops page numbers.
2. `split_document` cuts the flow into title, header fields, summary (الوصف) and body
   (النص الكامل).
3. `group_paragraphs` walks the lines in visual order and closes a paragraph at any of:
   - an exact section heading;
   - a vertical gap larger than 1.4 times the median line pitch (`GAP_FACTOR`);
   - a page boundary (the generator re-wraps what is left of a paragraph on each new page, so
     the two halves are already in forward order);
   - a short line: one whose text stops more than 70 points before the left margin
     (`SHORT_LINE_INDENT`). In visual order that line is the leftover first line of the
     paragraph, so it is the last line of its group.
4. `logical_paragraphs` reverses the lines of each group and joins them. A paragraph printed
   twice in a row is kept once.

**Known residual error.** When the first line of a paragraph happens to fill the full width,
the short-line rule does not see the boundary. Two neighbouring paragraphs are then merged into
one group and come out in swapped order. Each sentence inside them is still intact; a quote that
spans the junction of the two is not. The size of this error is measured, not assumed; the
number is in `docs/ingestion-report.md`.

### Pseudonymization (`src/naib/ingest/pseudonymize.py`)

Rules only, per judgment, in two passes, applied before sectioning and before anything is
stored:

1. **Collect** names with four detectors:
   a. organisation keywords (شركة، مؤسسة، مصنع ...) followed by a name;
   b. a role followed by a slash or colon (for example "وكيل المدعي/ ...");
   c. standalone name lines, as printed in party blocks;
   d. a gazetteer of given names: a known first name followed by more name tokens. First names
      that are also ordinary words need stronger evidence (a name particle or a second given
      name).
2. **Apply**: replace every occurrence of every collected name with a placeholder that is
   stable inside the judgment (`شركة [أ]`, `شخص [ب]`). Matching tolerates alef, yeh and
   teh-marbuta variants and an optional space after عبد. Shorter forms of a collected person
   name are replaced too. Then remove direct identifiers by pattern: national ID or iqama,
   mobile number, IBAN, email, commercial-registration number.

Placeholders restart for every judgment, so a party cannot be linked across cases.

Two measuring functions exist beside the rules: `leak_scan` (direct identifiers still present;
must be empty) and `name_residue` (name candidates the gazetteer detector still finds).
`naib leak-scan` runs both over every stored judgment text, every audit row and every answer.

**Known limitation.** Detector (d) depends on the gazetteer. A rare first name that never
appears in a party block or after a role survives. `name_residue` uses the same gazetteer, so it
measures what the rules can still see, not names they cannot see at all: it is a lower bound on
the true residue. The measured figure is in `docs/ingestion-report.md`. Pseudonymization also
has false positives: an ordinary phrase replaced by a placeholder changes the stored text, so a
quote of the original wording would not verify.

## Alternatives

- **OCR the pages** (render each page and run Arabic OCR with layout analysis). An OCR engine
  reads lines in visual order too, so it would not fix the reversed paragraphs by itself; it
  would add recognition errors to text that is already digitally exact, and it is slow over
  5,000 files. It would only help for scanned PDFs; the pilot files that are kept carry a digital text
  layer. Rejected.
- **Fuzzy or order-free quote matching in the gate** instead of fixing the text. Simple.
  Rejected: it weakens the one check the project depends on (ADR-004) and leaves the lawyer
  reading scrambled paragraphs.
- **An NER model for names** (a pretrained Arabic named-entity model). Better recall on rare
  names, no gazetteer to maintain. Rejected for this release: legal Arabic differs from the
  news text such models are trained on; the output varies with model version and cannot be
  explained rule by rule; it competes with the embedder for the GPU; and it would still need
  the role and organisation rules for consistent placeholders. It is the first thing to try if
  the measured residue is judged too high.
- **An LLM pass** over each judgment, for reading order or for names. Likely the most accurate
  on unusual layouts and names. Rejected: it would send unredacted party names to an external
  provider, which defeats the purpose; it costs a model call per file on a free-tier key; it is
  not repeatable; and a model can silently rewrite legal text while "fixing" it, which would
  poison the source the citation gate trusts.
- **Drop party blocks entirely** instead of replacing names. Zero residue in those blocks.
  Rejected: names recur throughout the facts and reasons, and the reader needs to tell the
  parties apart; stable placeholders keep the text readable.

## Consequences

- Ingestion is deterministic: the same PDFs give the same rows, which makes the golden set and
  the citation gate stable.
- The reading-order rule is tied to this PDF generator. A different template needs a new look
  at the indent histogram before the constants can be trusted.
- The two constants (1.4 and 70 points) were chosen from the spike's measurements, not learned.
- Some real names remain in the stored text. The UI, the audit log and the text sent to the LLM
  provider can therefore contain them. This is a stated limit of the release, with a measured
  lower bound, not a solved problem.
- Direct identifiers are checked on a harder footing: pattern removal at ingestion, a second
  strip of the answer's free text in the harness, and `naib leak-scan` with a failing exit code.
- Judgment phrases in the golden set are taken from the database text, after both steps, so the
  evaluation tests what the system actually stores.

## References

- `src/naib/ingest/layout.py`, `src/naib/ingest/extract.py`, `src/naib/ingest/pseudonymize.py`
- `src/naib/ingest/judgments.py::parse_parts`, `src/naib/cli.py::_cmd_leak_scan`
- `tests/unit/test_layout.py`, `tests/unit/test_pseudonymize.py`,
  `tests/integration/test_ingest_judgments.py`
- `docs/extraction-spike.md`, `docs/ingestion-report.md`
- `docs/requirements.md` FR-033, FR-058, NFR-004
