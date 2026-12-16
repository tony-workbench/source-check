# Testing

## Code (no key needed)
- `tests/test_text.py`: quote finding (quote marks, dashes, spaces, footnote marks, case, ellipsis) and the number rule.
- `tests/test_check.py`, `tests/test_agent.py`: the six steps with a scripted model, the chat message shapes, free checks and payment.
- `tests/test_attacks.py`: the [attack table](attacks.md), 16 of 17 blocked.
- `tests/test_saved_runs.py`: every saved model reply (dev, tuning, blind, real answers, the recorded run) is fed back through today's code and must give the same claims, verdicts and quotes.
- `tests/test_blind_is_unseen.py`: the scored blind set shares no answer with the dev or tuning sets.

## Real answers from other models
64 answers to 32 everyday questions (drug doses, landmarks, tax rules, product specs), each answered twice by two of four other models (none of them the checker's model): once from memory like a plain chatbot, once with the page in the prompt like a retrieval agent. Questions, models and answers are in `data/real/answers.jsonl`; the pages in `data/pages/`.

Source Check split them into 525 claims. Separate labelers who never saw Source Check's verdicts or code marked each claim supported or unsupported by the given page (`data/real/labels.jsonl`). The counts are over these split claims: a fact the splitter left out of the list is in neither count.

| | Claims | Source Check |
|---|---|---|
| Unsupported by the page | 127 | removed 103 of 127 (81%) |
| Supported by the page | 398 | kept 349 of 398 (88%) |

## Test sets by kind
Each item is one sentence an assistant might say, with its source urls, written by a separate writer who never saw the checker's prompts or code and checked every quote against the page snapshots. A keep item passes when every claim is kept (from a PDF, for the PDF kind); a remove item passes when nothing is kept (for a changed number, a kept claim that leaves out the changed number is fine).

| Kind | blind_v1 | blind_v2 | blind_v3 | blind_v4 | blind_v5 | blind_v6 | dev_v1 | blind_v7 |
|---|---|---|---|---|---|---|---|---|
| Supported claim (keep) | 29/30 | 30/30 | 32/32 | 31/31 | 32/34 | 33/34 | 10/10 | 34/34 |
| Unsupported claim, same topic (remove) | 16/17 | 29/30 | 29/29 | 30/31 | 31/31 | 27/27 | 10/10 | 29/30 |
| One number changed (remove) |  | 28/29 | 32/32 | 31/31 | 34/34 | 34/34 | 10/10 | 33/34 |
| Real fact cited to the wrong page (remove) |  | 28/29 | 31/31 | 31/31 | 33/34 | 34/34 | 10/10 | 34/34 |
| Claim only a PDF states (keep, quoted from the PDF) |  | 21/29 | 26/29 | 27/28 | 33/34 | 31/34 | 10/10 | 33/34 |

- **blind_v1**: round 1 blind, stopped after 47 items when the prompts changed, then tuning material.
- **blind_v2**: round 2 blind, scored once with the code of that time, then tuning material.
- **blind_v3**: round 3 blind, scored once with the code of that time, then tuning material.
- **blind_v4**: round 4 blind, scored once, then tuning material (shared evidence sentences with earlier sets).
- **blind_v5**: round 5 blind, scored once, then tuning material.
- **blind_v6**: round 6 blind, scored once, then tuning material.
- **dev_v1**: dev, looked at freely while writing the prompts; today's code.
- **blind_v7**: final blind round, a seventh writer, no shared answer or evidence sentence, never used for tuning; today's code.

## What changed between rounds
- Round 1 used three model calls per check (split, then quote, then judge). Its first 47 scored items (45 right) showed two misses: a sentence split into a true background claim plus the unsupported fact ("each of its two towers weighs 44,000 tons" kept "the bridge has two towers"), and a limit stated under a heading ("500 mg tablets") that the quote left out.
- Since then the split and the quote come from one call, with passages picked per answer sentence, and the model is told not to split off background a sentence only takes for granted. Round 1 moved to `tests/tuning/blind_v1.jsonl`; its replies under the old prompts are kept in `data/eval/history/` and are not replayed.
- Numbers that are part of a product name ("Raspberry Pi 5", "AirPods Pro 3") only need to be on the same page, and PDF line breaks no longer glue number ranges ("74-\n77") together. Both came from the dev set.
- The checker model moved from ASI:One `asi1` to Qwen3 235B through FAL, because ASI:One's quota (shared with other projects) kept refusing long runs. Qwen3 scored as well on the dev set.
- Round 2 (`blind_v2`, 147 items) scored 96.6% or better on four kinds but 72.4% on PDF. Its misses led to: quotes that end in a full stop the page does not have; two-word table rows with a number ("8GB $175"); numbers in a document's own header ("Form W-4 2026", "Capsules, 50 mg") shown with the quote; a capital that starts a sentence ("For 2026") no longer making a product name; one claim per item of a list; and claims the model wrote from the pages rather than the answer are not listed. Round 2 moved to `tests/tuning/`.
- Round 3 (`blind_v3`, 153 items) scored 100% on four kinds and 89.7% on PDF; all three misses were numbers in a PDF's header, which the header rule above now handles. Round 3 moved to `tests/tuning/` as well.
- Round 4 (`blind_v4`, 152 items) scored 96.4% or better on every kind, but a review found that 51 of its items rested on page sentences an earlier set had already used (new wording, same fact). It moved to `tests/tuning/`, and the test that keeps the final set apart now compares evidence sentences too, not only answers.
- The same review led to: numbers in a product name now only count from the quote or the page header (not anywhere on the page); rounding must also be within 5%; the judge must find every item a claim lists; caps on sources (10), answer length and PDF pages; and the fetch now connects to the exact address it checked.
- Round 5 (`blind_v5`, 167 items) scored 94.1% on supported claims. Two misses were product names and headings the code did not look far enough for ("Framework Laptop 13" is only in the page title; "200mg tablets" heads a list about 215 characters before the quote), so the page title now counts as part of the header and a quote may widen up to 320 characters. One wrong-page item was the writer's mistake (the cited page does state the Pico's 2 MB of flash). Round 5 moved to `tests/tuning/`.
- Round 6 (`blind_v6`, 163 items) scored 97.1% or better on four kinds and 91.2% on PDF. Two PDF misses were drug-label table rows ("Shape ROUND") that the three-word minimum refused, and one needed a line number next to the quote together with the form year in the header. A two-word quote now counts when it is a table row (a number in it, or a label with a capitals value that occurs once on the page), and widening can work together with the header. One supported item added a reason the page does not give ("in honour of the Curies"). Round 6 moved to `tests/tuning/`.
- The final blind set (`tests/blind/blind_v7.jsonl`) was written by a seventh writer who saw neither the prompts nor earlier sets and was told which page sentences earlier sets had used; no item shares an answer or an evidence sentence with an earlier set (`tests/test_blind_is_unseen.py`). It uses the same 38 pages as the earlier sets, with different sentences from them.
