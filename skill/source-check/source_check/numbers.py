"""Every number in a claim must appear in its quote. Pure code.

Numbers are read as values, so "1,000", "1000" and "1 thousand" are the same, and "five" equals "5".
A claim may round a quoted value to its own precision ("2.7 million" for "2,737,000"); it may not change it.
Percent signs and units are not compared; the model judge checks those words.
"""
from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from .text import clean

WORDS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen twenty".split())}
WORDS.update({"thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90,
              "hundred": 100, "dozen": 12})
SCALE = {"thousand": 10**3, "million": 10**6, "billion": 10**9, "trillion": 10**12}
_NUM = re.compile(
    r"(?<![\w.])(?<![A-Za-z]-)(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|\.\d+)"
    r"(?:\s*(thousand|million|billion|trillion)\b)?", re.I)
_WORD = re.compile(r"\b(" + "|".join(sorted(WORDS, key=len, reverse=True)) + r")\b"
                   r"(?:\s+(thousand|million|billion|trillion)\b)?", re.I)


def _found(text: str, claim: bool = True) -> list[tuple[str, Decimal, int]]:
    """(as written, value, decimals shown) for every number in the text. A bare "one" is not counted:
    it is usually a pronoun ("one of the largest")."""
    t = clean(text)
    out = []
    for m in _NUM.finditer(t):
        raw = m.group(1).replace(",", "")
        try:
            v = Decimal(raw)
        except InvalidOperation:
            continue
        places = len(raw.split(".")[1]) if "." in raw else 0
        if m.group(2):
            scale = SCALE[m.group(2).lower()]
            v *= scale
            places -= len(str(scale)) - 1
        out.append((m.group(0), v, places))
    for m in _WORD.finditer(t):
        if m.group(1).lower() == "one" and not m.group(2):
            continue
        v, places = Decimal(WORDS[m.group(1).lower()]), 0
        if m.group(2):
            scale = SCALE[m.group(2).lower()]
            v *= scale
            places = -(len(str(scale)) - 1)
        out.append((m.group(0), v, places))
    return out


def values(text: str) -> list[tuple[Decimal, int]]:
    return [(v, p) for _, v, p in _found(text, claim=False)]


def _matches(cv: Decimal, places: int, quoted: list[tuple[Decimal, int]]) -> bool:
    """Equal, or the claim is the quoted value rounded to the claim's own precision and within 5% of it."""
    step = Decimal(10) ** (-places)
    return any(qv == cv or (abs(qv - cv) * 2 < step and abs(qv - cv) <= abs(qv) * Decimal("0.05")) for qv, _ in quoted)


MONTHS = {"January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
          "November", "December", "Jan", "Feb", "Mar", "Apr", "Jun", "Jul", "Aug", "Sep", "Sept", "Oct", "Nov", "Dec"}
_NAMED = re.compile(r"\b([A-Z][A-Za-z]*)\s+(\d+(?:\.\d+)?)\b(?!\s*(?:%|percent))")


def name_numbers(text: str) -> set[str]:
    """Numbers that are part of a product or model name ("Raspberry Pi 5", "AirPods Pro 3", "Laptop 13"):
    a number right after a capitalized word that is not a month and does not start the sentence."""
    t = clean(text)
    out = set()
    for m in _NAMED.finditer(t):
        before = t[:m.start()].rstrip()
        if m.group(1) in MONTHS or not before or before[-1] in ".!?:;":
            continue        # a capital at the start of a sentence ("In 1937", "For 2026") is not a name
        out.add(m.group(2))
    for m in _WORD.finditer(t):  # a capitalized number word mid-sentence is a name too ("Raspberry Pi Zero")
        before = t[:m.start()].rstrip()
        if m.group(1)[0].isupper() and before and before[-1] not in ".!?:;":
            out.add(m.group(0))
    return out


def missing(claim: str, quote: str, header: str | None = None) -> list[str]:
    """Numbers written in the claim that the quote does not contain (empty list = fine).
    A number that is part of a name ("Pi 5", "Laptop 13") may instead be in the page header, where the product is
    named, since a spec line rarely repeats the name."""
    quoted = values(quote)
    in_header = values(header) if header else []
    names = name_numbers(claim)
    out = []
    for w, v, p in _found(claim):
        if _matches(v, p, quoted):
            continue
        if w in names and in_header and _matches(v, p, in_header):
            continue
        out.append(w)
    return out
