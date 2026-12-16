# Source Check: every claim, with the sentence it came from

An agent tells you the dose, the date or the spec, and you can't tell which parts it read and which it made up.

Source Check takes any agent's answer plus its links, keeps each claim only if a page really says it, shows the exact sentence beside it, and removes the rest. A claim with no matching quote on the page is always removed, whatever the model thinks.

![Another model's answer about loratadine: claims backed by the FDA label light up green with the quote beside them; the others are struck out in red](docs/first-screen.png)

**Removed 81% of unsupported claims, kept 88% of supported ones** (103 of 127 and 349 of 398, in 64 real answers from four other models).

[Try it live, no key](https://tony-workbench.github.io/source-check/) · [Start here: 1, 5 or 15 minutes](START_HERE.md)

Uses [Fetch.ai uAgents](https://fetch.ai) (Chat Protocol for people in ASI:One, a typed `CheckRequest` for agents, Payment Protocol per check) and an open model (Qwen3 235B through FAL by default; ASI:One `asi1` or any OpenAI-compatible endpoint also work).

## Add it to your agent
```python
from source_check import check                      # pip install -r requirements.txt
r = check(answer_text, ["https://...", "https://....pdf"])
r.kept, r.dropped, r.clean_answer()                 # claim + url + quote (+ PDF page); claim + reason
```
Or load [`skill/source-check/`](skill/source-check/SKILL.md) as a skill (Claude-style agents, Finch skills): the agent cites its own quotes and `scripts/verify.py` checks them in code, no key needed. Or send `CheckRequest(answer, sources)` to the Fetch.ai agent.

## How it works
```mermaid
flowchart LR
  A[Answer + links] --> S[Model: split into claims]
  S --> P[Code: pick passages<br/>Model: copy a quote]
  P --> F{Code: is the quote<br/>on that page?}
  F -- no --> X[Removed]
  F -- yes --> N{Code: every number<br/>in the quote?}
  N -- no --> X
  N -- yes --> J{Model: does the quote<br/>say the claim?}
  J -- no / partly --> X
  J -- yes --> K[Kept, with url + quote]
```
- **Code reads the pages.** Web pages and PDFs (drug labels, product briefs, tax forms) become text; hidden text never counts, and only public addresses are fetched.
- **Code finds the quote.** Spacing, quote marks, dashes, footnote marks and case are normalized; one changed word means not found. Words skipped with "..." are shown to the reader.
- **Code checks the numbers.** Every number in the claim must be in the quote ("1,280" = "1280", "five" = "5", rounding only to the claim's precision and within 5%). If one is missing, code may widen the shown quote up to 320 characters to take in a nearby heading, or show the page title and header ("Form W-4 2026", "Loratadine, 10 mg"); a number in a product name ("Pi 5") may also come from the header. Whatever was used is shown beside the claim.
- **The model only reads.** It splits the answer, copies a candidate quote, and says whether a quote code already found states the claim.
- **Three ways in.** A chat message with an answer and links, a question with links, or just a question (Source Check searches, answers from the pages it read, and checks itself).

## Try it
```bash
git clone https://github.com/tony-workbench/source-check && cd source-check
python3.13 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
python -m source_check demo && ./verify.sh
```
No key needed: `demo` replays the recorded real run, and every test uses the page snapshots in `data/pages/`. With a key (`FAL_KEY` by default; `SOURCE_CHECK_PROVIDER=asi1` with `ASI_ONE_API_KEY`; or any OpenAI-compatible endpoint via `SOURCE_CHECK_PROVIDER=openai`, `SOURCE_CHECK_BASE_URL`, `SOURCE_CHECK_MODEL`, `SOURCE_CHECK_API_KEY`): `python -m source_check check "answer" URL...`. To run the agent: set `SOURCE_CHECK_SEED`, then `python -m source_check serve` (Agentverse mailbox) or `serve --local`.

## Proof
| Check | Result |
|---|---|
| Real answers from four other models to 32 everyday questions, labeled by someone who never saw the verdicts | removed 103 of 127 unsupported claims, kept 349 of 398 supported ones |
| Unseen cases written by a separate writer (a seventh set; six earlier sets became tuning material): supported, unsupported, changed number, wrong page, PDF-only | 96.6% or better on every kind, 163/166 ([per kind](docs/testing.md)) |
| Attacks that try to get an unsupported claim kept ([table](docs/attacks.md)) | 16 of 17 blocked |
| Every saved model reply replayed through today's code | same verdicts (`tests/test_saved_runs.py`) |
| Real run: a Research Agent and Source Check over Fetch.ai, real model | [`data/run.json`](data/run.json) |

## Limits
- Whether a found quote says the claim is the model's call; a fooled judge can pass a real but narrower quote. The quote is always shown beside the claim.
- A claim backed only by two sentences far apart on the page is removed.
- Pages that need JavaScript or a login read as empty; their claims are removed.
- Bare-question search uses Wikipedia only.
- The real-answer counts are over the claims Source Check split out; a fact the splitter missed is in neither count.

## Docs
[Design](docs/design.md) · [Testing](docs/testing.md) · [Attacks](docs/attacks.md) · [Agentverse listing](docs/LISTING.md) · [Skill](skill/source-check/SKILL.md)

## License
MIT, Tony Hu
