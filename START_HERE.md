# Start here

## 1 minute
Open the [live page](https://tony-workbench.github.io/source-check/). It replays one real run: another model's answer about loratadine goes to the Source Check agent over Fetch.ai. Each claim lights up green with the sentence from the FDA drug label beside it, or is struck out in red with the reason. Then the clean answer, with only the backed claims.

## 5 minutes
| Step | Command | You should see |
|---|---|---|
| Install | `pip install -r requirements.txt` | |
| Replay the recorded real run | `python -m source_check demo` | each claim KEPT with its quote and page, or REMOVED with the reason |
| Run every check | `./verify.sh` | `ALL CHECKS PASSED` |
| Try to break it | `python -m source_check attack` | every row blocked except a fooled judge on a real but narrower quote |
| Check your own answer (needs a model key) | `python -m source_check check "answer text" URL` | the clean answer, the quotes, what was removed |

## 15 minutes
- `source_check/check.py`: the six steps; look for where a claim is dropped before the model is asked.
- `source_check/text.py`: how a quote is found on a page, and what an ellipsis may skip.
- `source_check/numbers.py`: every number in a claim must be in its quote.
- `source_check/fetch.py`: web pages and PDFs to text; hidden text and private addresses refused.
- `skill/source-check/SKILL.md`: the same check as a skill an agent loads.
- `source_check/agent.py`: the Fetch.ai agent (CheckRequest, Chat Protocol, Payment Protocol).

## What to check
| What | Where to see it | Command or test |
|---|---|---|
| Built on Fetch.ai, Chat and Payment Protocols | `source_check/agent.py`, `docs/LISTING.md` | `python -m source_check serve` |
| A claim with no quote on the page is always removed | `source_check/check.py` | `tests/test_check.py`, `tests/test_attacks.py` |
| Numbers must be in the quote | `source_check/numbers.py` | `tests/test_text.py` |
| Works on PDFs (drug labels, product briefs, tax forms) | `data/pages/` | the `pdf` kind in `docs/testing.md` |
| Measured on other models' real answers | `data/real/` | `scripts/build_proof.py` |
| Blind set never used for tuning | `tests/blind/` | `tests/test_blind_is_unseen.py` |
| Numbers come from today's code | `data/eval/`, `data/real/checked.json` | `tests/test_saved_runs.py` replays every saved model reply |
| Drop-in for other agents | `skill/source-check/` | `python skill/source-check/scripts/verify.py claims.json` |
