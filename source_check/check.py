"""check(answer, sources): keep only the claims whose quote is really on the page and says the claim.

Steps (the model proposes, code decides):
 1. code reads every source (web page, PDF, or text you pass in);
 2. code picks the passages that share the most words with each sentence of the answer;
 3. the model splits the answer into claims and copies, for each, a quote and its url from those passages;
 4. code looks for that quote on that page (whitespace, quote marks, dashes and case normalized). Not there:
    dropped. On another source you gave: kept with the url corrected;
 5. code checks that every number in the claim is in the quote. Missing: dropped;
 6. the model says whether the found quote, with the sentence around it, states the claim. Only "yes" is kept.
A claim with no matching quote is always dropped; the model cannot overrule steps 4 and 5.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass, field

from . import numbers
from .fetch import FetchError, Page, Store, get
from .model import JUDGE, PROPOSE, SPLIT, LLM
from .text import clean, find, norm, sentences

URL = re.compile(r"https?://[^\s<>()\"']+[^\s<>()\"'.,;:!?]")

PASSAGES_PER_CLAIM = 8
MAX_SOURCES = 10     # sources read per check; more are reported as unreadable
MAX_ANSWER = 20_000  # characters of answer per check
WIDEN = 320          # characters a quote may be widened on each side to take in a number from its heading


@dataclass
class Claim:
    claim: str
    span: str = ""
    cited_url: str | None = None
    kept: bool = False
    url: str | None = None
    quote: str | None = None
    page: int | None = None
    reason: str = ""            # why it was dropped, or "" when kept
    step: str = ""              # quote | number | support | source
    url_fixed: bool = False
    header: str | None = None   # the page header, when a number of the claim is only there (the judge reads it)
    header_shown: str | None = None   # the few header words that hold that number (shown to the reader)
    proposed_quote: str | None = None
    proposed_url: str | None = None
    judge: str | None = None


@dataclass
class Result:
    answer: str
    claims: list[Claim] = field(default_factory=list)
    unreadable: dict = field(default_factory=dict)   # url -> why it could not be read

    @property
    def kept(self):
        return [c for c in self.claims if c.kept]

    @property
    def dropped(self):
        return [c for c in self.claims if not c.kept]

    def clean_answer(self) -> str:
        """The answer with only kept claims, each followed by a numbered source, then the sources.
        A sentence whose claims were all kept stays as written; from a sentence that lost a claim, only the
        kept claims remain, in their stand-alone wording."""
        urls, parts = [], []

        def mark(c):
            if c.url not in urls:
                urls.append(c.url)
            return f"[{urls.index(c.url) + 1}]"

        sents = sentences(self.answer)
        where = {}
        for c in self.claims:
            k = next((i for i, snt in enumerate(sents) if c.span and c.span in snt), None)
            if k is None and sents:             # no exact span: the sentence sharing the most words with the claim
                words = set(_tokens(c.claim))
                k = max(range(len(sents)), key=lambda i: len(words & set(_tokens(sents[i]))))
            where.setdefault(k, []).append(c)
        for k in sorted(i for i in where if i is not None) + ([None] if None in where else []):
            cs = where[k]
            if k is not None and all(c.kept for c in cs):
                marks = "".join(dict.fromkeys(mark(c) for c in cs))
                parts.append(f"{sents[k].rstrip()} {marks}")
            else:
                parts += [f"{c.claim.rstrip()} {mark(c)}" for c in cs if c.kept]
        body = " ".join(parts) if parts else "Nothing in this answer could be backed by the sources."
        return body + ("\n\n" + "\n".join(f"[{i}] {u}" for i, u in enumerate(urls, 1)) if urls else "")

    def to_dict(self) -> dict:
        return {"answer": self.answer, "claims": [asdict(c) for c in self.claims],
                "kept": len(self.kept), "dropped": len(self.dropped), "unreadable": self.unreadable,
                "clean_answer": self.clean_answer()}


# ---------- passage ranking (code) ----------
_TOK = re.compile(r"[a-z0-9]+(?:[.,][0-9]+)*")


def _tokens(s: str) -> list[str]:
    out = []
    for t in _TOK.findall(clean(s).lower()):
        t = t.replace(",", "")
        if len(t) > 3 and t.endswith("s") and not t[-2].isdigit():
            t = t[:-1]
        out.append(t)
    return out


class Passages:
    def __init__(self, pages: dict[str, Page]):
        self.items = []                    # (url, index, sentence)
        for url, p in pages.items():
            for i, s in enumerate(sentences(p.text)):
                self.items.append((url, i, s))
        self.toks = [Counter(_tokens(s)) for _, _, s in self.items]
        df = Counter(t for c in self.toks for t in c)
        n = max(1, len(self.items))
        self.idf = {t: math.log(1 + n / d) for t, d in df.items()}
        self.by_url = {}
        for k, (url, i, s) in enumerate(self.items):
            self.by_url.setdefault(url, []).append(k)

    def _window(self, k: int) -> str:
        url, i, _ = self.items[k]
        ks = [j for j in (k - 1, k, k + 1) if 0 <= j < len(self.items) and self.items[j][0] == url]
        return " ".join(self.items[j][2] for j in ks)

    def top(self, claim: str, n: int = PASSAGES_PER_CLAIM, prefer: str | None = None) -> list[tuple[str, str]]:
        q = set(_tokens(claim))
        scores = []
        for k, c in enumerate(self.toks):
            s = sum(self.idf.get(t, 0) for t in q if t in c)
            if s:
                scores.append((s / (1 + 0.02 * sum(c.values())), k))
        scores.sort(reverse=True)
        picked, out = [], []
        per_url = Counter()
        order = [k for _, k in scores]
        if prefer in self.by_url:   # the page the answer itself cited gets its best three passages first
            order = [k for k in order if self.items[k][0] == prefer][:3] + order
        for k in order:
            if any(abs(k - j) <= 1 and self.items[k][0] == self.items[j][0] for j in picked):
                continue
            picked.append(k)
            per_url[self.items[k][0]] += 1
            out.append((self.items[k][0], self._window(k)))
            if len(out) >= n:
                break
        return out


def _context(page: Page, start: int, end: int, chars: int = 280) -> str:
    text = page.clean if len(page.clean) == len(page.norm) else page.norm
    a = max(0, start - chars)
    b = min(len(text), end + chars)
    return ("…" if a else "") + text[a:b] + ("…" if b < len(text) else "")


def _header_bit(head: str, shown: str, claim: str) -> str:
    """The smallest run of header words that still supplies the claim's missing numbers, plus a few words around it."""
    words = head.split()
    for size in range(1, 17):
        for i in range(0, max(1, len(words) - size + 1)):
            if not numbers.missing(claim, shown + " " + " ".join(words[i:i + size]), head):
                return " ".join(words[max(0, i - 4):i + size + 2])
    return head


def _span_in(span: str, answer: str) -> str | None:
    """The answer's own text for a span the model copied, allowing for case, spacing and end punctuation."""
    span = (span or "").strip().strip(".,;: ")
    if not span:
        return None
    if span in answer:
        return span
    a, q = norm(answer), norm(span)
    i = a.find(q)
    if i >= 0 and len(a) == len(answer):
        return answer[i:i + len(q)]
    return None


def _from_answer(claim: str, answer: str) -> bool:
    """Most of the claim's words are the answer's words (the claim was reworded to stand alone)."""
    words = {t for t in _tokens(claim) if len(t) > 3 or t.isdigit()}
    return bool(words) and len(words & set(_tokens(answer))) >= 0.7 * len(words)


def _widen(page: Page, start: int, end: int, claim: str, reach: int = WIDEN, extra: str = ""):
    """The shortest stretch of page around a found quote, at most `reach` characters wider on each side and
    cut at word boundaries, that holds every number of the claim. Unchanged if there is none."""
    text = page.clean if len(page.clean) == len(page.norm) else page.norm
    lefts = [start] + [i + 1 for i in range(start - 1, max(-1, start - reach - 1), -1) if text[i] == " "] + \
        ([0] if start <= reach else [])
    rights = [end] + [i for i in range(end, min(len(text), end + reach)) if text[i] == " "] + \
        ([len(text)] if len(text) - end <= reach else [])
    best = None
    for a in lefts:
        for b in rights:
            if not numbers.missing(claim, text[a:b] + extra, page.header) and (best is None or b - a < best[1] - best[0]):
                best = (a, b)
                break
    return (best[0], best[1], text[best[0]:best[1]].strip()) if best else (start, end, text[start:end])


def _locate(quote: str, url: str | None, pages: dict[str, Page]):
    """(url, start, end, shown, fixed) where the quote really is: its own page first, then the other sources."""
    if not quote:
        return None
    order = ([url] if url in pages else []) + [u for u in pages if u != url]
    for u in order:
        hit = find(quote, pages[u].norm, pages[u].clean)
        if hit:
            return u, hit[0], hit[1], hit[2], u != url
    return None


def _match_url(url, pages: dict[str, Page]) -> str | None:
    if not url or not isinstance(url, str):
        return None
    from .fetch import key
    for u in pages:
        if key(u) == key(url):
            return u
    return url


def _rows(reply, name) -> list[dict]:
    """The list under `name` in a model reply, keeping only dict items; anything else counts as nothing."""
    rows = reply.get(name) if isinstance(reply, dict) else None
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def read_sources(sources, store: Store | None = None, live: bool | None = None):
    """sources: urls, or dicts {"url", "text"} for text you already have. Returns (pages, unreadable)."""
    pages, bad = {}, {}
    sources = list(sources or [])
    for s in sources[MAX_SOURCES:]:
        bad[s["url"] if isinstance(s, dict) else str(s)] = f"more than {MAX_SOURCES} sources"
    for s in sources[:MAX_SOURCES]:
        if isinstance(s, dict):
            url = s["url"]
            page = Page(url=url, text=s["text"], kind=s.get("kind", "given")) if s.get("text") else None
        else:
            url, page = str(s), None
        if page is None:
            try:
                page = get(url, store, live)
            except (FetchError, Exception) as e:   # noqa: B014 - any failure means the page is unreadable
                bad[url] = f"{type(e).__name__}: {e}"[:200]
                continue
        pages[url] = page
    return pages, bad


def check(answer: str, sources, *, llm=None, store: Store | None = None, live: bool | None = None,
          claims: list[dict] | None = None) -> Result:
    """Check an answer against its sources.

    answer: text written by any agent or model.
    sources: list of urls (web pages or PDFs) or {"url", "text"} dicts.
    claims: optional, skip the split step: [{"claim", "quote", "url"}] from an agent that cites its own quotes.
    Returns a Result: .kept (claim, url, quote, page) and .dropped (claim, reason), .clean_answer().
    """
    llm = llm or LLM()
    if len(answer) > MAX_ANSWER:
        raise ValueError(f"answer longer than {MAX_ANSWER} characters")
    pages, bad = read_sources(sources, store, live)
    result = Result(answer=answer, unreadable=bad)

    if not pages:
        result.claims = [Claim(claim=c["claim"], span=c.get("span", "")) for c in (claims or [])] or \
            [Claim(claim=s, span=s) for s in sentences(answer)]
        for c in result.claims:
            c.reason, c.step = "no source could be read", "source"
        return result
    ranker = Passages(pages)

    # 2 + 3. split into claims and copy a quote for each (one model call), from passages picked by code
    proposals = {}
    if claims is None:
        blocks = []
        for k, sent in enumerate(sentences(answer)):
            cited = next((_match_url(u, pages) for u in URL.findall(sent) if _match_url(u, pages) in pages), None)
            ps = ranker.top(URL.sub(" ", sent), prefer=cited)
            body = "\n".join(f"  [url: {u}]\n  <passage>{t}</passage>" for u, t in ps) or "  (no passage shares words)"
            blocks.append(f"Sentence {k}: {sent}\n{body}")
        raw = _rows(llm(SPLIT.replace("{sentences}", "\n\n".join(blocks))), "claims")
        items = []
        for c in raw:
            if not c.get("claim"):
                continue
            cited = c.get("cited_url") if isinstance(c.get("cited_url"), str) else None
            item = Claim(claim=str(c["claim"]).strip(), span=str(c.get("span") or "").strip(), cited_url=_match_url(cited, pages))
            item.span = _span_in(item.span, answer)
            if item.span is None and not _from_answer(item.claim, answer):
                continue                        # a claim must come from the answer's own words; others are not the answer's
            item.span = item.span or ""
            quote = c.get("quote")
            proposals[len(items)] = (quote if isinstance(quote, str) else None,
                                     _match_url(c.get("url") if isinstance(c.get("url"), str) else None, pages))
            items.append(item)
    else:
        items = [Claim(claim=c["claim"], span=c.get("span", ""), cited_url=_match_url(c.get("url"), pages))
                 for c in claims]
        proposals = {i: (c.get("quote"), _match_url(c.get("url"), pages)) for i, c in enumerate(claims) if c.get("quote")}
        need = [i for i in range(len(items)) if i not in proposals]
        if need:                                # claims brought without quotes: the model copies one
            blocks = []
            for i in need:
                ps = ranker.top(items[i].claim, prefer=items[i].cited_url)
                body = "\n".join(f"  [url: {u}]\n  <passage>{t}</passage>" for u, t in ps) or "  (no passage shares words)"
                blocks.append(f"Claim {i}: {items[i].claim}\n{body}")
            for q in _rows(llm(PROPOSE.replace("{items}", "\n\n".join(blocks))), "quotes"):
                try:
                    i = int(q.get("id"))
                except (TypeError, ValueError):
                    continue
                if i in need:
                    quote = q.get("quote")
                    proposals[i] = (quote if isinstance(quote, str) else None, _match_url(q.get("url"), pages))
    result.claims = items
    if not items:
        return result

    # 4 + 5. is the quote on the page, and are the numbers in it (code)
    to_judge = []
    for i, c in enumerate(items):
        quote, url = proposals.get(i, (None, None))
        c.proposed_quote, c.proposed_url = quote, url
        if not quote:
            c.reason, c.step = "no sentence on the sources states this", "quote"
            continue
        hit = _locate(quote, url, pages)
        if not hit:
            c.reason, c.step = "the proposed quote is not on the page", "quote"
            continue
        u, start, end, shown, fixed = hit
        miss = numbers.missing(c.claim, shown, pages[u].header)
        if miss:            # a number may sit in the heading or sentence right next to the quote: show that stretch too
            start, end, shown = _widen(pages[u], start, end, c.claim)
            miss = numbers.missing(c.claim, shown, pages[u].header)
        if miss:            # or in the document's own header ("Form W-4 2026", "Capsules, 50 mg"): show the header too,
            head = pages[u].header      # with the nearby stretch if the header alone does not hold every number
            s0, e0, wide = _widen(pages[u], start, end, c.claim, extra=" " + head)
            if not numbers.missing(c.claim, wide + " " + head, head):
                start, end, shown = s0, e0, wide
                c.header, c.header_shown, miss = head, _header_bit(head, shown, c.claim), []
        c.url, c.quote, c.url_fixed = u, shown, fixed and url is not None
        c.page = pages[u].page_of(shown)
        if miss:
            c.reason, c.step = f"{', '.join(miss)} is not in the quote", "number"
            continue
        to_judge.append((i, _context(pages[u], start, end)))

    # 6. does the found quote state the claim (model, only on quotes code found)
    if to_judge:
        blocks = [f"Claim {i}: {items[i].claim}\nQuote: \"{items[i].quote}\"\nSurrounding text: <page>{ctx}</page>"
                  + (f"\nDocument header: <page>{items[i].header}</page>" if items[i].header else "")
                  for i, ctx in to_judge]
        out = _rows(llm(JUDGE.replace("{items}", "\n\n".join(blocks))), "verdicts")
        verdict = {}
        for v in out:
            try:
                verdict[int(v.get("id"))] = v
            except (TypeError, ValueError):
                continue
        for i, _ in to_judge:
            v = verdict.get(i) or {}
            c = items[i]
            c.judge = str(v.get("supports", "")).lower()
            if c.judge == "yes":
                c.kept = True
            else:
                c.reason = f"the quote does not say this ({c.judge or 'no answer'}): {v.get('why', '')}".strip()
                c.step = "support"
    return result


def verify_quotes(claims: list[dict], sources, *, store: Store | None = None, live: bool | None = None) -> list[dict]:
    """Code only, no model: for each {"claim", "quote", "url"}, is the quote on that page, and are the claim's
    numbers in it? For agents that judge support themselves (see skill/source-check/SKILL.md)."""
    pages, bad = read_sources(sources or [c.get("url") for c in claims if c.get("url")], store, live)
    out = []
    for c in claims:
        hit = _locate(c.get("quote") or "", _match_url(c.get("url"), pages), pages)
        row = {"claim": c.get("claim", ""), "found": bool(hit)}
        if hit:
            u, s, e, shown, fixed = hit
            row.update(url=u, quote=shown, page=pages[u].page_of(shown), url_fixed=fixed,
                       context=_context(pages[u], s, e),
                       numbers_missing=numbers.missing(c.get("claim", ""), shown, pages[u].header))
        else:
            row["why"] = bad.get(c.get("url"), "the quote is not on the page")
        out.append(row)
    return out
