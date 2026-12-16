---
name: source-check
description: Back every factual claim in an answer with the exact sentence it came from, and remove claims no source states. Use before sending any answer that states facts from web pages, PDFs, drug labels, policies, contracts or product specs, or when asked to cite sources, fact-check an answer, or "show where it says that".
---

# Source Check

Every claim you keep must carry a quote that is really on the page it cites. Code checks the quote; you only judge whether a found quote says the claim.

## When to use
- You wrote an answer from web pages or PDFs and are about to send it.
- Someone asks you to check another agent's answer against links.
- The answer has numbers, doses, dates, prices, limits or specs.

## Steps
1. Write your answer. Then list its claims, one fact each, with the quote you think backs it, copied exactly from the page, and the page's url:
   ```json
   [{"claim": "The main span is 1,280 m.", "quote": "Its main span is 4,200 feet (1,280 m)", "url": "https://en.wikipedia.org/wiki/Golden_Gate_Bridge"}]
   ```
2. Run the code check (no key needed; it fetches the pages, PDFs included):
   ```bash
   python scripts/verify.py claims.json
   ```
   For each claim it returns `found` (the quote is on that page after whitespace, quote marks and case are normalized), the exact `quote` shown, the `page` for PDFs, the surrounding `context`, and `numbers_missing` (numbers in the claim that the quote lacks).
3. Drop every claim where `found` is false or `numbers_missing` is not empty. Do not rewrite the quote to make it match; find the real sentence or drop the claim.
4. For each remaining claim, read the `quote` with its `context` and ask only: does this quote say the claim, with the same numbers, units and qualifiers? Drop it if the quote says less, says something else, or you are unsure.
5. Send only the kept claims, each followed by its quote and url. Say which claims you removed and why in one line each.

## Full check with a model (one call)
If a model key is set (`FAL_KEY` by default; `SOURCE_CHECK_PROVIDER=asi1` with `ASI_ONE_API_KEY`; `SOURCE_CHECK_PROVIDER=openai` with `SOURCE_CHECK_BASE_URL`, `SOURCE_CHECK_MODEL`, `SOURCE_CHECK_API_KEY`), the library does all of it:
```python
from source_check import check
r = check(answer_text, ["https://...", "https://....pdf"])
r.kept, r.dropped, r.clean_answer()
```
or `python scripts/check.py "answer text" URL [URL ...]`.

## Rules
- A claim without a quote found on its page is always removed, however sure you are.
- Every number in a claim must appear in its quote. A number in a product name ("Raspberry Pi 5") only needs to be on the same page.
- Never quote from memory. Never join far-apart sentences with "..."; pieces must sit close together, and the reader is shown everything in between.
