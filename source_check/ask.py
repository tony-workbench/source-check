"""Turn a chat message into a check: an answer plus links, a question plus links, or just a question.

Which of the three it is comes from the message's shape (code): links present and the rest is one sentence
ending in "?" is a question about those links; links present otherwise is an answer to check; no links is a
question, and the pages come from a Wikipedia search.
"""
from __future__ import annotations

import re

from .check import Passages, check, read_sources
from .model import ANSWER, LLM

URL = re.compile(r"https?://[^\s<>()\"']+[^\s<>()\"'.,;:!?]")


def split_message(text: str) -> tuple[str, list[str]]:
    urls = list(dict.fromkeys(URL.findall(text or "")))
    rest = URL.sub(" ", text or "")
    rest = re.sub(r"[ \t]+", " ", rest)
    rest = re.sub(r"\(\s*\)|\[\s*\]", "", rest).strip()
    return rest, urls


def is_question(rest: str) -> bool:
    one = rest.strip()
    return one.endswith("?") and len(re.findall(r"[.!?](?:\s|$)", one)) <= 1


def search(question: str, n: int = 3) -> list[str]:
    """Top Wikipedia articles for the question (public search API, no key)."""
    import time
    import httpx
    for wait in (0, 5, 20, 60):                  # Wikimedia answers 429 when busy: wait and ask again
        time.sleep(wait)
        r = httpx.get("https://en.wikipedia.org/w/api.php", timeout=20, trust_env=False,
                      params={"action": "query", "list": "search", "srsearch": question, "format": "json", "srlimit": n},
                      headers={"User-Agent": "source-check/1.0 (https://github.com/tony-workbench/source-check)"})
        if r.status_code != 429:
            break
    r.raise_for_status()
    hits = r.json().get("query", {}).get("search", [])
    return ["https://en.wikipedia.org/wiki/" + h["title"].replace(" ", "_") for h in hits]


def answer_question(question: str, urls: list[str], llm, store=None, live=None) -> str:
    pages, _ = read_sources(urls, store, live)
    if not pages:
        return ""
    ps = Passages(pages).top(question, n=10)
    body = "\n".join(f"[url: {u}]\n<passage>{t}</passage>" for u, t in ps)
    return str(llm(ANSWER.replace("{question}", question).replace("{passages}", body)).get("answer", "")).strip()


def handle(text: str, llm=None, store=None, live=None, searcher=search):
    """Returns (mode, answer checked, sources, Result)."""
    llm = llm or LLM()
    rest, urls = split_message(text)
    if urls and not is_question(rest):
        return "answer", rest, urls, check(rest, urls, llm=llm, store=store, live=live)
    question = rest
    if not urls:
        urls = searcher(question)
    answer = answer_question(question, urls, llm, store, live)
    mode = "question+links" if URL.search(text or "") else "question"
    return mode, answer, urls, check(answer, urls, llm=llm, store=store, live=live)


def reply_text(result) -> str:
    """The chat reply: the clean answer first, then each kept quote, then what was dropped and why."""
    k, d = result.kept, result.dropped
    lines = [f"Kept {len(k)} of {len(result.claims)} claims.", "", result.clean_answer()]
    if k:
        lines += ["", "Backed by:"]
        for c in k:
            where = f"{c.url}" + (f", page {c.page}" if c.page else "")
            lines.append(f"- {c.claim}\n  \"{c.quote}\" ({where})" + (f"\n  page header: \"{c.header_shown}\"" if c.header_shown else ""))
    if d:
        lines += ["", "Removed:"]
        lines += [f"- {c.claim} ({c.reason})" for c in d]
    if result.unreadable:
        lines += ["", "Could not read: " + ", ".join(result.unreadable)]
    return "\n".join(lines)
