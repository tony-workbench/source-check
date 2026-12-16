"""Text normalization and quote finding. Pure code, no model.

A quote counts as found only if, after the same normalization is applied to the quote and the page,
it is a substring of the page. An ellipsis ("..." or "…") may join pieces that appear in order within
one passage; the quote shown to the reader is then the full stretch of page text from the first piece
to the last, so words left out by an ellipsis are shown, never hidden.
"""
from __future__ import annotations

import re
import unicodedata

_TRANSLATE = str.maketrans({
    "‘": "'", "’": "'", "‚": "'", "‛": "'", "′": "'", "`": "'",
    "“": '"', "”": '"', "„": '"', "‟": '"', "″": '"',
    "‐": "-", "‑": "-", "‒": "-", "–": "-", "—": "-", "―": "-", "−": "-",
    " ": " ", " ": " ", " ": " ", " ": " ", " ": " ",
    "­": None, "​": None, "‌": None, "‍": None, "﻿": None,
})
_REFS = re.compile(r"\[(?:\d{1,3}|[a-z]|note \d+|citation needed|nb \d+)\]", re.I)
_ELLIPSIS = re.compile(r"\s*(?:\.\s*\.\s*\.|…)\s*")
MAX_GAP = 400          # characters an ellipsis may skip
_TABLE_VALUE = re.compile(r"^\W*[A-Z][a-z]+\s+[A-Z]{3,}\W*$")   # "Shape ROUND", "Color WHITE"
MIN_PIECE_WORDS = 3    # words a quote, and each piece around an ellipsis, must have (two: see find)


def clean(s: str) -> str:
    """Readable form: unicode folded, footnote marks removed, PDF line-break hyphens joined, spaces collapsed."""
    s = unicodedata.normalize("NFKC", s or "").translate(_TRANSLATE)
    s = re.sub(r"([a-z])-\n([a-z])", r"\1\2", s)
    s = _REFS.sub("", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"\s+([,.;:!?)])", r"\1", s)
    s = re.sub(r"([(])\s+", r"\1", s)
    return s.strip()


def norm(s: str) -> str:
    """Matching form: clean() plus case folding."""
    return clean(s).casefold()


def find(quote: str, page_norm: str, page_clean: str | None = None):
    """Where the quote sits on the page, or None.

    page_norm is norm(page). Returns (start, end, shown) where shown is the page text the reader sees.
    norm() never changes string length relative to clean() for the casefold of ASCII; for safety
    shown is cut from page_clean only when the lengths agree, else from page_norm.
    """
    q = norm(quote).strip(" \"'.,;:!?")
    if not q:
        return None
    pieces = [p.strip(" \"'.,;:!?") for p in _ELLIPSIS.split(q)]
    pieces = [p for p in pieces if p]
    if not pieces:
        return None
    if len(pieces) > 1 and any(len(p.split()) < MIN_PIECE_WORDS for p in pieces):
        return None
    if len(pieces) == 1 and len(q.split()) < MIN_PIECE_WORDS and not (len(q.split()) == 2 and (
            re.search(r"\d", q) or (_TABLE_VALUE.search(quote) and page_norm.count(q) == 1))):
        return None   # a two-word quote is a table row: a number in it ("8GB $175"), or a label with a capitals
                      # value found once on the page ("Shape ROUND"); a fragment like "the bridge" never counts
    start = 0
    while True:
        first = page_norm.find(pieces[0], start)
        if first < 0:
            return None
        end, ok = first + len(pieces[0]), True
        for p in pieces[1:]:
            nxt = page_norm.find(p, end)
            if nxt < 0 or nxt - end > MAX_GAP:
                ok = False
                break
            end = nxt + len(p)
        if ok:
            src = page_clean if page_clean is not None and len(page_clean) == len(page_norm) else page_norm
            return first, end, src[first:end]
        start = first + 1


_SENT = re.compile(r"(?<=[.!?])\s+(?=[\"'(]?[A-Z0-9])")


def sentences(text: str) -> list[str]:
    out = []
    for block in re.split(r"\n\s*\n|\n(?=[A-Z•\-*])", text or ""):
        block = clean(block)
        if block:
            out.extend(s for s in _SENT.split(block) if s.strip())
    return out
