"""Fetch Saudi laws from the Bureau of Experts site and split them into article chunks.

``laws.boe.gov.sa`` is the official publisher of Saudi laws.  This module does two things:

* a polite fetcher: it reads ``robots.txt`` first, obeys it, waits at least
  :data:`MIN_DELAY_SECONDS` between any two requests to the same host, sends a generic
  User-Agent, and stores the raw HTML with a manifest (url, time, sha256);
* a parser that turns a saved law page into one record per article.  Article text is taken
  from the HTML as is; only whitespace is cleaned.  Nothing is paraphrased or filled in.
  Two things are added from the page's own markup: the numbers of ``<ol>`` list items
  (the browser draws them, the HTML does not contain them) and, for an amended article,
  the site's amendment note after the body (the body itself is the pre-amendment text).

The site serves an incomplete TLS chain (the intermediate certificate is missing).
Verification is never switched off.  The system trust store is tried first (on Windows it
usually already holds the intermediate).  When that fails, the intermediate is downloaded
from the "CA Issuers" URL named in the leaf certificate and added to a CA bundle; the chain
is then verified against that bundle, so a wrong intermediate still fails.

Run again with ``python -m naib.ingest.boe``.
"""

from __future__ import annotations

import argparse
import hashlib
import http.cookiejar
import json
import re
import socket
import ssl
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

USER_AGENT = "Mozilla/5.0 (compatible; research-crawler)"
MIN_DELAY_SECONDS = 10.0
BOE_HOST = "laws.boe.gov.sa"
ROBOTS_URL = f"https://{BOE_HOST}/robots.txt"
_TIMEOUT_SECONDS = 60.0
_MAX_REDIRECTS = 5

_REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_RAW_DIR = _REPO_ROOT / "data" / "raw" / "boe"
DEFAULT_OUTPUT = _REPO_ROOT.parent / "knowledge-base" / "laws" / "commercial_laws_additions.jsonl"

# DER encoding of the "CA Issuers" access method OID (1.3.6.1.5.5.7.48.2), followed by a
# context tag 6 (uniformResourceIdentifier) and a one-byte length.
_CA_ISSUERS_RE = re.compile(
    rb"\x06\x08\x2b\x06\x01\x05\x05\x07\x30\x02\x86([\x01-\x7f])", re.DOTALL
)


class BoeError(RuntimeError):
    """The site could not be fetched or verified; the caller must stop, not improvise."""


@dataclass(frozen=True)
class LawSource:
    """One law page to fetch."""

    law_name: str
    url: str
    tier: str
    filename: str


SOURCES: tuple[LawSource, ...] = (
    LawSource(
        law_name="نظام المحاكم التجارية",
        url=f"https://{BOE_HOST}/BoeLaws/Laws/LawDetails/38334008-3b70-4c6c-b3af-aba3016a8061/1",
        tier="procedure",
        filename="commercial_courts_law.html",
    ),
    LawSource(
        law_name="نظام ضمان الحقوق بالأموال المنقولة",
        url=f"https://{BOE_HOST}/BoeLaws/Laws/LawDetails/e2c00ba7-2af3-41fa-a1ab-ab9f00af1dec/1",
        tier="core",
        filename="movable_collateral_law.html",
    ),
)


# --------------------------------------------------------------------------------------
# Fetching
# --------------------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Surface redirects to the caller so every hop goes through the delay gate."""

    def redirect_request(self, *args: object, **kwargs: object) -> None:
        return None


class PoliteFetcher:
    """HTTP GET with a per-host delay, a generic User-Agent and a verified TLS context."""

    def __init__(
        self,
        ca_bundle: Path | None = None,
        min_delay: float = MIN_DELAY_SECONDS,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._min_delay = min_delay
        self._sleep = sleep
        self._clock = clock
        self._last_request: dict[str, float] = {}
        self._cookies = http.cookiejar.CookieJar()
        self._robots: dict[str, RobotFileParser] = {}
        self.ca_bundle = ca_bundle
        self.request_count = 0

    def wait_turn(self, host: str) -> None:
        """Block until ``min_delay`` has passed since the last request to ``host``."""
        last = self._last_request.get(host)
        if last is not None:
            remaining = self._min_delay - (self._clock() - last)
            if remaining > 0:
                self._sleep(remaining)
        self._last_request[host] = self._clock()
        self.request_count += 1

    def _context(self) -> ssl.SSLContext:
        context = ssl.create_default_context()
        if self.ca_bundle is not None and self.ca_bundle.exists():
            context.load_verify_locations(cafile=str(self.ca_bundle))
        return context

    def set_robots(self, host: str, robots_txt: str) -> None:
        parser = RobotFileParser()
        parser.parse(robots_txt.splitlines())
        self._robots[host] = parser

    def allowed(self, url: str) -> bool:
        parser = self._robots.get(urlsplit(url).netloc)
        return True if parser is None else parser.can_fetch(USER_AGENT, url)

    def get(self, url: str) -> bytes:
        """GET ``url`` and return the body; redirects are followed one polite hop at a time."""
        current = url
        for _ in range(_MAX_REDIRECTS + 1):
            parts = urlsplit(current)
            if parts.scheme not in ("http", "https"):
                raise BoeError(f"unsupported URL scheme: {current}")
            if not self.allowed(current):
                raise BoeError(f"robots.txt disallows {current}")
            opener = urllib.request.build_opener(
                _NoRedirect(),
                urllib.request.HTTPCookieProcessor(self._cookies),
                urllib.request.HTTPSHandler(context=self._context()),
            )
            request = urllib.request.Request(current, headers={"User-Agent": USER_AGENT})
            self.wait_turn(parts.netloc)
            try:
                with opener.open(request, timeout=_TIMEOUT_SECONDS) as response:
                    body: bytes = response.read()
                    return body
            except urllib.error.HTTPError as exc:
                location = exc.headers.get("Location")
                if exc.code in (301, 302, 303, 307, 308) and location:
                    current = urljoin(current, location)
                    continue
                raise BoeError(f"HTTP {exc.code} for {current}") from exc
        raise BoeError(f"too many redirects for {url}")


def is_tls_verification_error(exc: BaseException) -> bool:
    """True when ``exc`` (or its cause chain) is a certificate verification failure."""
    seen: BaseException | None = exc
    while seen is not None:
        if isinstance(seen, ssl.SSLCertVerificationError):
            return True
        reason = getattr(seen, "reason", None)
        seen = reason if isinstance(reason, BaseException) else seen.__cause__
    return False


def ca_issuers_url(leaf_der: bytes) -> str | None:
    """Return the "CA Issuers" URL from the Authority Information Access extension."""
    match = _CA_ISSUERS_RE.search(leaf_der)
    if match is None:
        return None
    length = match.group(1)[0]
    raw = leaf_der[match.end() : match.end() + length]
    return raw.decode("ascii", errors="strict")


def _leaf_certificate(fetcher: PoliteFetcher, host: str) -> bytes:
    """Read the server's leaf certificate.

    This is a bare TLS handshake used only to *read* the certificate so that its issuer can
    be located.  No HTTP request is sent and no content is accepted over this connection.
    """
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.check_hostname = False
    context.verify_mode = ssl.CERT_NONE
    fetcher.wait_turn(host)
    with (
        socket.create_connection((host, 443), timeout=_TIMEOUT_SECONDS) as raw,
        context.wrap_socket(raw, server_hostname=host) as tls,
    ):
        der = tls.getpeercert(binary_form=True)
    if der is None:
        raise BoeError(f"{host} presented no certificate")
    return der


def _to_pem(certificate: bytes) -> str:
    if b"-----BEGIN CERTIFICATE-----" in certificate:
        return certificate.decode("ascii").strip() + "\n"
    return ssl.DER_cert_to_PEM_cert(certificate)


def _root_bundle() -> str:
    """The Mozilla root set shipped by ``certifi`` when it is installed, else nothing.

    The system trust store is always loaded as well (see ``PoliteFetcher._context``).
    """
    try:
        import certifi
    except ImportError:
        return ""
    return Path(certifi.where()).read_text(encoding="ascii")


def build_ca_bundle(fetcher: PoliteFetcher, host: str, bundle_path: Path) -> str:
    """Write roots + the site's missing intermediate to ``bundle_path``; return the AIA URL."""
    leaf = _leaf_certificate(fetcher, host)
    issuer_url = ca_issuers_url(leaf)
    if issuer_url is None:
        raise BoeError(f"leaf certificate of {host} names no CA Issuers URL; cannot verify")
    intermediate = fetcher.get(issuer_url)
    bundle_path.parent.mkdir(parents=True, exist_ok=True)
    bundle_path.write_text(
        _root_bundle()
        + f"\n# Intermediate for {host}, from {issuer_url}\n"
        + _to_pem(intermediate),
        encoding="ascii",
    )
    return issuer_url


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def _load_manifest(path: Path) -> list[dict[str, str | None]]:
    if not path.exists():
        return []
    entries: list[dict[str, str | None]] = json.loads(path.read_text(encoding="utf-8"))
    return entries


def _record_in_manifest(
    raw_dir: Path, filename: str, url: str, body: bytes, law_name: str | None
) -> None:
    manifest_path = raw_dir / "manifest.json"
    entries = [entry for entry in _load_manifest(manifest_path) if entry.get("file") != filename]
    entries.append(
        {
            "file": filename,
            "url": url,
            "fetched_at": _now_iso(),
            "sha256": sha256_hex(body),
            "law_name": law_name,
        }
    )
    entries.sort(key=lambda entry: str(entry["file"]))
    manifest_path.write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def fetch_sources(
    sources: Sequence[LawSource],
    raw_dir: Path = DEFAULT_RAW_DIR,
    refresh: bool = False,
    fetcher: PoliteFetcher | None = None,
) -> PoliteFetcher:
    """Download ``robots.txt`` and every missing law page into ``raw_dir``."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    bundle_path = raw_dir / "ca-bundle.pem"
    fetcher = fetcher or PoliteFetcher(ca_bundle=bundle_path)
    missing = [s for s in sources if refresh or not (raw_dir / s.filename).exists()]
    if not missing:
        return fetcher

    try:
        robots = fetcher.get(ROBOTS_URL)
    except (urllib.error.URLError, ssl.SSLError) as exc:
        if not is_tls_verification_error(exc):
            raise BoeError(f"cannot reach {ROBOTS_URL}: {exc}") from exc
        build_ca_bundle(fetcher, BOE_HOST, bundle_path)
        try:
            robots = fetcher.get(ROBOTS_URL)
        except (urllib.error.URLError, ssl.SSLError) as retry_exc:
            raise BoeError(
                f"TLS verification of {BOE_HOST} still fails with the intermediate added; "
                "stopping instead of disabling verification"
            ) from retry_exc
    (raw_dir / "robots.txt").write_bytes(robots)
    _record_in_manifest(raw_dir, "robots.txt", ROBOTS_URL, robots, None)
    fetcher.set_robots(BOE_HOST, robots.decode("utf-8", errors="replace"))

    for source in missing:
        try:
            body = fetcher.get(source.url)
        except (urllib.error.URLError, ssl.SSLError) as exc:
            raise BoeError(f"cannot fetch {source.url}: {exc}") from exc
        (raw_dir / source.filename).write_bytes(body)
        _record_in_manifest(raw_dir, source.filename, source.url, body, source.law_name)
    return fetcher


# --------------------------------------------------------------------------------------
# Parsing
# --------------------------------------------------------------------------------------

_LAW_TEXT_ID = "divLawText"
_ARTICLE_CLASS = "article_item"
_CANCELED_CLASS = "canceled-article"
_BODY_CLASS = "HTMLContainer"
_POPUP_CLASS = "popup-list"
_BUTTONS_CLASS = "article_btns"
_AMENDMENTS_LINK_CLASS = "ancArticlePrevVersions"
_TITLE_CLASS = "system_title"

_VOID_TAGS = frozenset({"br", "img", "input", "hr", "meta", "link"})
_BLOCK_TAGS = frozenset(
    {"p", "div", "li", "ol", "ul", "h1", "h2", "h3", "h4", "h5", "h6", "table", "tr"}
)
# The site writes ordered lists as <ol><li>, so the item numbers exist only in the browser
# rendering.  They are restored in the "1- " form the site itself types in other articles.
_LIST_MARKER = "{n}- "

_ARTICLE_PREFIX_RE = re.compile(r"^الماد[ةه]\s+")
_INLINE_SPACE_RE = re.compile(r"[ \t\r\f\v ]+")


@dataclass(frozen=True)
class Article:
    """One article as shown on the page."""

    heading: str
    body: str
    amendments_label: str
    amendments: str
    canceled: bool

    @property
    def number(self) -> str:
        """The ordinal as written in the heading, e.g. ``الخامسة والعشرون``."""
        return _ARTICLE_PREFIX_RE.sub("", self.heading).rstrip(": ").strip()

    @property
    def text(self) -> str:
        """Heading, body, then the site's amendment note when the article has one."""
        parts = [self.heading, self.body]
        if self.amendments:
            parts += [self.amendments_label, self.amendments]
        return "\n".join(part for part in parts if part)


@dataclass(frozen=True)
class ParsedLaw:
    preamble: str
    articles: tuple[Article, ...]


def clean_text(raw: str) -> str:
    """Whitespace cleanup only: collapse spaces, trim lines, drop empty lines."""
    lines = (_INLINE_SPACE_RE.sub(" ", line).strip() for line in raw.split("\n"))
    return "\n".join(line for line in lines if line)


@dataclass(frozen=True)
class _Element:
    tag: str
    classes: frozenset[str]


class _LawPageParser(HTMLParser):
    """Collect the preamble and the articles inside ``div#divLawText``."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.preamble: list[str] = []
        self.articles: list[Article] = []
        self._stack: list[_Element] = []
        self._inside = False
        self._title_seen = False
        self._list_counters: list[int | None] = []
        self._pending_marker = ""
        self._parts: dict[str, list[str]] = {}
        self._canceled = False

    # -- where does the current text belong? -------------------------------------------

    def _has_class(self, name: str) -> bool:
        return any(name in element.classes for element in self._stack)

    def _target(self) -> list[str] | None:
        if not self._inside:
            return None
        if not self._has_class(_ARTICLE_CLASS):
            return None if self._title_seen else self.preamble
        if self._has_class(_AMENDMENTS_LINK_CLASS):
            return self._parts["amendments_label"]
        if self._has_class(_BUTTONS_CLASS):
            return None
        in_popup = self._has_class(_POPUP_CLASS)
        if self._has_class(_BODY_CLASS):
            return self._parts["amendments" if in_popup else "body"]
        if not in_popup and any(element.tag == "h3" for element in self._stack):
            return self._parts["heading"]
        return None

    def _emit(self, text: str) -> None:
        target = self._target()
        if target is not None:
            target.append(text)

    # -- HTMLParser callbacks ----------------------------------------------------------

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = frozenset((attributes.get("class") or "").split())
        if not self._inside:
            if attributes.get("id") != _LAW_TEXT_ID:
                return
            self._inside = True
        if tag == "br":
            self._emit("\n")
        if tag in _VOID_TAGS:
            return
        if _ARTICLE_CLASS in classes:
            self._parts = {"heading": [], "body": [], "amendments_label": [], "amendments": []}
            self._canceled = _CANCELED_CLASS in classes
        if _TITLE_CLASS in classes:
            self._title_seen = True
        if tag in ("ol", "ul"):
            self._list_counters.append(0 if tag == "ol" else None)
        self._stack.append(_Element(tag, classes))
        if tag in _BLOCK_TAGS:
            self._emit("\n")
        if tag == "li" and self._list_counters:
            count = self._list_counters[-1]
            if count is not None:
                self._list_counters[-1] = count + 1
                self._pending_marker = _LIST_MARKER.format(n=count + 1)

    def handle_endtag(self, tag: str) -> None:
        if not self._inside or all(element.tag != tag for element in self._stack):
            return
        while self._stack:
            if self._stack[-1].tag in _BLOCK_TAGS:
                self._emit("\n")
            closed = self._stack.pop()
            self._close(closed)
            if closed.tag == tag:
                break
        if not self._stack:
            self._inside = False

    def _close(self, element: _Element) -> None:
        if element.tag in ("ol", "ul") and self._list_counters:
            self._list_counters.pop()
        if _ARTICLE_CLASS in element.classes:
            cleaned = {name: clean_text("".join(parts)) for name, parts in self._parts.items()}
            self.articles.append(Article(canceled=self._canceled, **cleaned))

    def handle_data(self, data: str) -> None:
        text = data.replace("\n", " ")
        if self._pending_marker and text.strip():
            text = self._pending_marker + text.lstrip()
            self._pending_marker = ""
        self._emit(text)


def parse_law_page(html: str) -> ParsedLaw:
    """Split a saved BOE ``LawDetails`` page into its preamble and its articles."""
    parser = _LawPageParser()
    parser.feed(html)
    parser.close()
    return ParsedLaw(
        preamble=clean_text("".join(parser.preamble)),
        articles=tuple(parser.articles),
    )


# --------------------------------------------------------------------------------------
# Chunk records
# --------------------------------------------------------------------------------------

Chunk = dict[str, str | int | None]


def document_id_for(url: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, url))


def build_chunks(source: LawSource, law: ParsedLaw, indexed_at: str) -> list[Chunk]:
    """One chunk for the preamble (no article number), then one chunk per article.

    An article the site marks as cancelled (``مادة ملغية``) gets status ``superseded``.
    """
    document_id = document_id_for(source.url)
    entries: list[tuple[str | None, str, str]] = []
    if law.preamble:
        entries.append((None, law.preamble, "in_force"))
    entries.extend(
        (article.number, article.text, "superseded" if article.canceled else "in_force")
        for article in law.articles
    )
    return [
        {
            "chunk_id": f"{document_id}:{index}",
            "document_id": document_id,
            "law_name": source.law_name,
            "article_number": number,
            "chunk_index": index,
            "tier": source.tier,
            "status": status,
            "source_type": "saudi_law",
            "source_url": source.url,
            "indexed_at": indexed_at,
            "text": text,
        }
        for index, (number, text, status) in enumerate(entries)
    ]


def iter_chunks(
    sources: Sequence[LawSource], raw_dir: Path, indexed_at: str
) -> Iterator[tuple[LawSource, list[Chunk]]]:
    for source in sources:
        html = (raw_dir / source.filename).read_text(encoding="utf-8")
        law = parse_law_page(html)
        if not law.articles:
            raise BoeError(f"no articles found in {source.filename}; the page layout changed")
        yield source, build_chunks(source, law, indexed_at)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch BOE law pages and write article chunks.")
    parser.add_argument("--raw-dir", type=Path, default=DEFAULT_RAW_DIR)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--refresh", action="store_true", help="fetch the pages again")
    args = parser.parse_args(argv)

    fetcher = fetch_sources(SOURCES, raw_dir=args.raw_dir, refresh=args.refresh)
    print(f"requests made: {fetcher.request_count}")

    lines: list[str] = []
    for source, chunks in iter_chunks(SOURCES, args.raw_dir, _now_iso()):
        articles = sum(1 for chunk in chunks if chunk["article_number"] is not None)
        print(f"{source.filename}: {articles} articles, {len(chunks)} chunks")
        lines.extend(json.dumps(chunk, ensure_ascii=False) for chunk in chunks)
    with args.output.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("\n".join(lines) + "\n")
    print(f"wrote {len(lines)} chunks to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
