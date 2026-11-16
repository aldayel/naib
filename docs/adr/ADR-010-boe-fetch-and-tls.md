# ADR-010: Filling law gaps from laws.boe.gov.sa with verified TLS

| Field | Value |
|---|---|
| Status | Accepted |
| Date | 2026-11-16 |
| Owner | team member (to assign) |
| Deciders | Team |

## Context

The original law store (49 laws, 5,067 chunks) lacked laws that commercial lawyers need every
day: نظام المحاكم التجارية (1441 AH), its executive regulation, and
نظام ضمان الحقوق بالأموال المنقولة. Without the Commercial Courts Law the agent could not answer
basic procedural questions (jurisdiction, appeal periods, payment orders), and pilot judgments
cite it constantly. Legal text must never be invented or reconstructed from memory, so the
missing laws had to come from an official publisher.

`laws.boe.gov.sa` (the Bureau of Experts at the Council of Ministers) is the official publisher
of Saudi laws and needs no login. The site serves an incomplete TLS chain: the intermediate
certificate is missing, so a strict client that does not already hold it fails verification.

## Decision

Fetch the two laws that the site hosts, once, with `src/naib/ingest/boe.py`
(`python -m naib.ingest.boe`), under these rules:

**Politeness.**
- `robots.txt` is fetched first, stored, and obeyed for every later URL (`PoliteFetcher.allowed`).
- At least 10 seconds between any two requests to the host (`MIN_DELAY_SECONDS`), including
  redirect hops, which are followed one at a time.
- A generic User-Agent with no personal or project details.
- Pages already on disk are not fetched again unless `--refresh` is given. The fetch on
  2026-11-16 made three requests: `robots.txt` and the two law pages.
- The raw HTML is kept in `data/raw/boe/` (gitignored) with `manifest.json`: URL, fetch time and
  SHA-256 of each file.

**TLS.** Verification is never switched off.
1. The system trust store is tried first.
2. If verification fails, the server's leaf certificate is read over a bare handshake that sends
   no request and accepts no content. Its "CA Issuers" URL (Authority Information Access) names
   where the missing intermediate (a DigiCert certificate) can be downloaded. The intermediate
   is added to a local CA bundle next to the root certificates.
3. The chain is then verified against that bundle. A wrong or forged intermediate still fails,
   because it must chain to a trusted root.
4. If verification still fails, the fetch stops with an error. There is no "insecure" option in
   the code.

**Parsing.** `parse_law_page` turns a saved page into one record per article. Article text is
taken from the HTML as it stands; only whitespace is cleaned. Two things are added from the
page's own markup, never from outside: the numbers of ordered-list items (the browser draws
them; the HTML does not contain them) and, for an amended article, the site's amendment note
after the body (the body the page shows is the pre-amendment text). An article the site marks as cancelled gets status `superseded`. A page with no
articles raises an error instead of producing an empty law.

**Result.** 127 chunks in `knowledge-base/laws/commercial_laws_additions.jsonl`, in the same
schema as the original law file: نظام المحاكم التجارية (96 articles and a preamble) and
نظام ضمان الحقوق بالأموال المنقولة (29 articles and a preamble). `naib ingest laws` loads both
files; the law table has 5,194 rows, all embedded.

**What was not fetched.** The executive regulation of the Commercial Courts Law
(اللائحة التنفيذية لنظام المحاكم التجارية). The BOE site does not host it. The Ministry of
Justice page that shows it is a JavaScript shell over an undocumented API; calling that API
would be scraping an interface that is not offered for the purpose, and the text could not be
verified against a stable page. It remains a known gap.

## Alternatives

- **Disable certificate verification for this host.** One line, and common advice for this
  error. Rejected: the whole point is that the text is official; without verification the client
  cannot know it is talking to the publisher.
- **Ship a hand-downloaded intermediate certificate in the repository.** Simple and offline.
  Rejected: it goes stale when the site renews its chain and asks the reader to trust a file of
  unknown origin. Reading the issuer URL from the live leaf certificate needs no trust in a
  committed file.
- **Copy the law text by hand from the site or from a PDF.** No fetch code. Rejected: not
  reproducible, easy to make silent copy errors in 125 articles, and no record of source and
  hash.
- **Use a third-party legal site or a search-engine cache.** Might also have the executive
  regulation. Rejected: unofficial text with unknown edits is exactly what the project must not
  cite.
- **Call the Ministry of Justice API for the executive regulation.** Would close the gap.
  Rejected for now, for the reasons above; the right route is to ask for an official copy.
- **Let the model answer from memory for the missing regulation.** Rejected outright: the
  citation gate would drop it anyway, and it is the failure the project exists to prevent.

## Consequences

- Questions on commercial procedure can now be answered from the corpus, and the golden set has
  items that need the two new laws.
- Questions that need the executive regulation must get "not found". Pilot judgments cite that
  regulation often, so those citations are not resolved by the citation graph, and
  `judgments_citing` cannot find them. The golden set has an item for this gap (GS-032).
- The fetched text is the consolidated text shown by the site on 2026-11-16. For an amended
  article the stored chunk is the pre-amendment body followed by the site's amendment note, so
  the model and the lawyer must read the note to know the current wording.
- The parser depends on the page's current markup (`div#divLawText`, `article_item`); a layout
  change is detected (no articles found) but needs a parser update.
- The script writes its output file into the knowledge-base folder. It adds a new file and does
  not modify existing ones, but it is the one place where project code writes there.
- The additions are not listed in `laws_index.csv` (49 rows); law names for the alias table are
  also read from the database.

## References

- `src/naib/ingest/boe.py`, `tests/unit/test_boe.py`, `tests/fixtures/boe_sample.html`
- `data/raw/boe/manifest.json`, `data/raw/boe/robots.txt`
- `knowledge-base/laws/commercial_laws_additions.jsonl`
- `docs/requirements.md` FR-060; ADR-003
