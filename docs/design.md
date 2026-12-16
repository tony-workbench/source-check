# Design

## The guarantee
A claim is kept only when code has found its quote on the page it cites and every number in the claim is in that quote. The model can never keep a claim on its own: if no quote is found, the claim is removed before the model is asked anything about it.

## Steps
| Step | Who | What |
|---|---|---|
| Read the sources | code (`fetch.py`) | Web pages become text without scripts, styles, templates or hidden elements; PDFs become text page by page (`pypdf`). Only public http(s) addresses are fetched, every redirect is checked, and pages are capped at 8 MB. |
| Split into claims | model | One fact per claim, each with the exact words of the answer it came from (`span`) and the link the answer gave for it, if any. A span that is not really in the answer is not used. |
| Pick passages | code (`check.py`, `Passages`) | Sentences are ranked by shared words, weighted so rare words count more; the eight best three-sentence passages per claim are shown to the model, the cited page first. |
| Propose a quote | model | Copies the words from one passage that state the claim, with that passage's url, or says none does. |
| Find the quote | code (`text.find`) | After folding unicode, quote marks, dashes, spaces, footnote marks and case, the quote must be a substring of the page. Pieces joined by "..." must be in order, at least 3 words each and within 400 characters, and the reader is shown the whole stretch between them. If the quote is on another source the caller gave, the claim keeps that source's url. |
| Check numbers | code (`numbers.py`) | Every number in the claim must appear in the quote as a value ("1,280" = "1280", "five" = "5", "2.7 million" may round "2,737,000"). A number that is part of a name ("Raspberry Pi 5") only needs to be on the same page. |
| Judge support | model | Sees the claim, the found quote and about 280 characters around it. Only "yes" keeps the claim; "partly" and "no" remove it. |

## What the model is never trusted with
- Whether a quote exists (code searches the page).
- Whether the numbers match (code compares values).
- Which page a quote is on (code finds it; a wrong url is corrected or the claim removed).
- Fetching (code fetches, and only public addresses).

## What is left to the model
Whether a real quote states the claim. That is the one row of the [attack table](attacks.md) that is not blocked: a fooled judge can pass a real quote that says something narrower. The reader always sees the exact quote beside each kept claim.

## Three ways to use it
- Library: `source_check.check(answer, sources)`, and `verify_quotes(claims, sources)` for code-only checks with no model.
- Skill folder: `skill/source-check/` holds `SKILL.md`, two scripts and a copy of the library. An agent that loads it writes its own claims and quotes, runs `scripts/verify.py`, and judges only the quotes code found.
- Fetch.ai agent: `CheckRequest(answer, sources, claims=None)` returns `CheckReply(data=…)` with every claim, quote and reason; the Chat Protocol takes an answer with links, a question with links, or a bare question (Source Check then searches Wikipedia, answers from the pages it read, and checks its own answer). The first checks from each caller are free; then packs are paid through the Payment Protocol and confirmed on the Fetch.ai ledger.

## Model
Qwen3 235B (`qwen/qwen3-235b-a22b-2507`) through FAL's OpenRouter route by default (`FAL_KEY`). `SOURCE_CHECK_PROVIDER=asi1` uses ASI:One `asi1` with `ASI_ONE_API_KEY`; `SOURCE_CHECK_PROVIDER=openai` with `SOURCE_CHECK_BASE_URL`, `SOURCE_CHECK_MODEL`, `SOURCE_CHECK_API_KEY` uses any OpenAI-compatible endpoint. Qwen3 was picked because it scored as well as `asi1` on the dev set (48/50 and 50/50) while ASI:One's shared quota kept refusing long runs.

## Offline
`data/pages/` holds gzip-compressed text snapshots (`zcat` reads them) of every page the tests and the recorded run read (`scripts/snapshot.py` refreshes them). A snapshot is used when one exists; `SOURCE_CHECK_OFFLINE=1` forbids live fetching.
