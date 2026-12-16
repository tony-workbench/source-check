"""Fetch a web page or PDF as plain text, and keep small text snapshots so checks run offline.

Only public http(s) addresses are fetched: every hop of a redirect is checked, and hosts that resolve to
private, loopback, link-local or reserved addresses are refused. Hidden page parts (script, style,
templates, elements marked hidden or display:none) are not part of the page text, so a quote cannot come
from text a reader never sees.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import ipaddress
import json
import os
import re
import socket
from dataclasses import dataclass, field
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit, urlunsplit

from .text import clean, norm

MAX_BYTES = 8_000_000
MAX_CHARS = 400_000
MAX_PDF_PAGES = 200
UA = "source-check/1.0 (+https://github.com/tony-workbench/source-check)"
DEFAULT_STORE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "pages")


class FetchError(Exception):
    pass


@dataclass
class Page:
    url: str
    text: str                      # readable text; PDF pages are separated by \f
    kind: str = "html"             # html | pdf | given
    title: str = ""
    parts: list[str] = field(default_factory=list)
    _norm: str | None = None
    _clean: str | None = None

    def __post_init__(self):
        if not self.parts:
            self.parts = self.text.split("\f") if self.kind == "pdf" else [self.text]

    @property
    def clean(self) -> str:
        if self._clean is None:
            self._clean = clean(self.text)
        return self._clean

    @property
    def norm(self) -> str:
        if self._norm is None:
            self._norm = norm(self.text)
        return self._norm

    @property
    def header(self) -> str:
        """The page title and its first 300 characters: where a page names its product, strength or form year."""
        top = self.clean[:300]
        return f"{clean(self.title)} | {top}" if self.title and clean(self.title) not in top else top

    def page_of(self, quote: str) -> int | None:
        """1-based PDF page holding the quote's start, or None for a web page."""
        if self.kind != "pdf":
            return None
        from .text import find
        for i, part in enumerate(self.parts, 1):
            if find(quote, norm(part)):
                return i
        first = re.split(r"\s*(?:\.\.\.|…)\s*", norm(quote))[0][:60]
        for i, part in enumerate(self.parts, 1):
            if first and first in norm(part):
                return i
        return None


def key(url: str) -> str:
    """One spelling per address: no fragment, lowercase scheme and host, no trailing slash."""
    s = urlsplit(url.strip())
    path = s.path.rstrip("/") or ""
    return urlunsplit((s.scheme.lower(), s.netloc.lower(), path, s.query, ""))


# ---------- HTML to text ----------
SKIP = {"script", "style", "noscript", "template", "svg", "head", "iframe", "object", "canvas", "math", "select", "option"}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}
BLOCK = {"p", "div", "section", "article", "li", "ul", "ol", "table", "tr", "td", "th", "h1", "h2", "h3", "h4", "h5",
         "h6", "blockquote", "pre", "dd", "dt", "dl", "figcaption", "caption", "header", "footer", "main", "nav",
         "aside", "br", "hr", "summary", "details", "tbody", "thead"}
NOISE_CLASS = re.compile(r"\b(mw-editsection|reference|navbox|catlinks|mw-jump-link|reflist|sr-only|visually-hidden|hidden|d-none|is-hidden|screen-reader-text)\b")


def _hidden(tag, attrs) -> bool:
    a = {k.lower(): (v or "") for k, v in attrs}
    style = a.get("style", "").replace(" ", "").lower()
    return ("hidden" in a or a.get("aria-hidden", "").lower() == "true"
            or "display:none" in style or "visibility:hidden" in style
            or bool(NOISE_CLASS.search(a.get("class", ""))))


class _Text(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.main, self.title = [], [], ""
        self.stack = []          # (tag, skipping) for non-void tags
        self.in_main = 0
        self.in_title = False

    def skipping(self):
        return any(s for _, s in self.stack)

    def handle_starttag(self, tag, attrs):
        if tag == "title":
            self.in_title = True
        if tag in VOID:
            if tag in ("br", "hr") and not self.skipping():
                self._emit("\n")
            return
        skip = tag in SKIP or _hidden(tag, attrs)
        self.stack.append((tag, skip))
        if tag in ("main", "article") and not self.skipping():
            self.in_main += 1
        if tag in BLOCK and not self.skipping():
            self._emit("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                was_skip = self.skipping()
                del self.stack[i:]
                if tag in ("main", "article") and not was_skip and self.in_main:
                    self.in_main -= 1
                if tag in BLOCK and not self.skipping():
                    self._emit("\n")
                return

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if not self.skipping():
            self._emit(data)

    def _emit(self, t):
        self.out.append(t)
        if self.in_main:
            self.main.append(t)


def html_to_text(html: str) -> tuple[str, str]:
    p = _Text()
    p.feed(html)
    p.close()
    whole, main = "".join(p.out), "".join(p.main)
    text = main if len(clean(main)) > 1500 else whole
    lines = [re.sub(r"[ \t\r\f\v]+", " ", ln).strip() for ln in text.split("\n")]
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(ln for ln in lines if ln or True)).strip()
    return text[:MAX_CHARS], clean(p.title)


def pdf_to_text(data: bytes) -> str:
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(data))
    parts = []
    for pg in list(reader.pages)[:MAX_PDF_PAGES]:
        try:
            parts.append((pg.extract_text() or "").replace("\f", " "))
        except Exception:
            parts.append("")
    return "\f".join(parts)[:MAX_CHARS]


# ---------- network ----------
def _public_ip(host: str) -> str | None:
    """The address to connect to, or None when the name resolves to any non-public address.
    The fetch connects to this exact address, so a second DNS answer cannot point it somewhere else."""
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except (socket.gaierror, UnicodeError):
        return None
    ips = [ipaddress.ip_address(i[4][0].split("%")[0]) for i in infos]
    if not ips or any(not ip.is_global or ip.is_multicast for ip in ips):
        return None
    ips.sort(key=lambda ip: ip.version)          # IPv4 first
    return str(ips[0])


def fetch_live(url: str, timeout: float = 45) -> Page:
    import httpx
    current = url
    for _ in range(6):
        s = urlsplit(current)
        if s.scheme not in ("http", "https") or not s.hostname:
            raise FetchError(f"not a web address: {current}")
        ip = _public_ip(s.hostname)
        if not ip:
            raise FetchError(f"not a public address: {s.hostname}")
        host_ip = f"[{ip}]" if ":" in ip else ip
        pinned = s._replace(netloc=host_ip + (f":{s.port}" if s.port else "")).geturl()
        headers = {"User-Agent": UA, "Accept": "*/*", "Host": s.netloc.rsplit("@", 1)[-1]}
        with httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False, headers=headers) as c:
            with c.stream("GET", pinned, extensions={"sni_hostname": s.hostname}) as r:
                if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                    current = urljoin(current, r.headers["location"])
                    continue
                if r.status_code != 200:
                    raise FetchError(f"HTTP {r.status_code}")
                body = bytearray()
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise FetchError("page too large")
                ctype = r.headers.get("content-type", "").lower()
                enc = r.encoding or "utf-8"
        data = bytes(body)
        if "pdf" in ctype or data[:5] == b"%PDF-":
            return Page(url=url, text=pdf_to_text(data), kind="pdf", title=os.path.basename(s.path))
        text, title = html_to_text(data.decode(enc, errors="replace"))
        return Page(url=url, text=text, kind="html", title=title)
    raise FetchError("too many redirects")


# ---------- snapshots ----------
class Store:
    """Text snapshots in a folder: index.json maps each address to a gzip-compressed text file (.txt.gz)."""

    def __init__(self, folder: str = DEFAULT_STORE):
        self.folder = folder
        self.index_path = os.path.join(folder, "index.json")
        self.index = json.load(open(self.index_path)) if os.path.exists(self.index_path) else {}

    def get(self, url: str) -> Page | None:
        e = self.index.get(key(url))
        if not e:
            return None
        path = os.path.join(self.folder, e["file"])
        if path.endswith(".gz"):
            with gzip.open(path, "rt", encoding="utf-8") as f:
                text = f.read()
        else:
            text = open(path, encoding="utf-8").read()
        return Page(url=e["url"], text=text, kind=e["kind"], title=e.get("title", ""))

    def put(self, page: Page, note: str = "") -> None:
        os.makedirs(self.folder, exist_ok=True)
        s = urlsplit(page.url)
        slug = re.sub(r"[^a-z0-9]+", "-", (s.netloc + s.path).lower()).strip("-")[:70]
        name = f"{slug}-{hashlib.sha1(key(page.url).encode()).hexdigest()[:6]}.txt.gz"
        with open(os.path.join(self.folder, name), "wb") as raw:      # mtime 0: the same text gives the same bytes
            with gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as f:
                f.write(page.text.encode("utf-8"))
        self.index[key(page.url)] = {"url": page.url, "file": name, "kind": page.kind, "title": page.title,
                                     **({"note": note} if note else {})}
        with open(self.index_path, "w") as f:
            json.dump(dict(sorted(self.index.items())), f, indent=1, ensure_ascii=False)


def get(url: str, store: Store | None = None, live: bool | None = None) -> Page:
    """A snapshot if there is one, otherwise the live page (unless SOURCE_CHECK_OFFLINE=1)."""
    store = store if store is not None else Store()
    snap = store.get(url)
    if snap:
        return snap
    if live is False or (live is None and os.environ.get("SOURCE_CHECK_OFFLINE") == "1"):
        raise FetchError("no snapshot and offline")
    page = fetch_live(url)
    if os.environ.get("SOURCE_CHECK_SAVE_PAGES") == "1":   # recorded runs keep what they read, for offline replay
        store.put(page, note="fetched during a recorded run")
    return page
