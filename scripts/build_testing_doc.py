"""Write docs/testing.md from data/proof.json and the saved eval results, so the page always shows the counts."""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = json.load(open(os.path.join(ROOT, "data", "proof.json")))
NAMES = {"supported": "Supported claim (keep)", "unsupported": "Unsupported claim, same topic (remove)",
         "wrong_number": "One number changed (remove)", "wrong_page": "Real fact cited to the wrong page (remove)",
         "pdf": "Claim only a PDF states (keep, quoted from the PDF)"}


def kind_rows(name, path=None):
    path = path or os.path.join(ROOT, "data", "eval", f"{name}.json")
    if not os.path.exists(path):
        return None
    import sys
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    sys.path.insert(0, ROOT)
    from eval import score
    from source_check.fetch import Store
    items = [json.loads(l) for d in ("dev", "blind", "tuning") for f in [os.path.join(ROOT, "tests", d, f"{name}.jsonl")]
             if os.path.exists(f) for l in open(f) if l.strip()]
    return score(items, json.load(open(path))["results"], Store())


r = P["real"]
out = ["# Testing", "",
       "## Code (no key needed)",
       "- `tests/test_text.py`: quote finding (quote marks, dashes, spaces, footnote marks, case, ellipsis) and the number rule.",
       "- `tests/test_check.py`, `tests/test_agent.py`: the six steps with a scripted model, the chat message shapes, free checks and payment.",
       f"- `tests/test_attacks.py`: the [attack table](attacks.md), {P['attacks_blocked']} of {P['attacks']} blocked.",
       "- `tests/test_saved_runs.py`: every saved model reply (dev, tuning, blind, real answers, the recorded run) is fed back through today's code and must give the same claims, verdicts and quotes.",
       "- `tests/test_blind_is_unseen.py`: the scored blind set shares no answer with the dev or tuning sets.", "",
       "## Real answers from other models",
       f"{r['answers']} answers to {r['answers'] // 2} everyday questions (drug doses, landmarks, tax rules, product specs), each answered twice by two of four other models (none of them the checker's model): once from memory like a plain chatbot, once with the page in the prompt like a retrieval agent. Questions, models and answers are in `data/real/answers.jsonl`; the pages in `data/pages/`.",
       "",
       f"Source Check split them into {r['claims']} claims. Separate labelers who never saw Source Check's verdicts or code marked each claim supported or unsupported by the given page (`data/real/labels.jsonl`). The counts are over these split claims: a fact the splitter left out of the list is in neither count.",
       "", "| | Claims | Source Check |", "|---|---|---|",
       f"| Unsupported by the page | {r['unsupported']} | removed {r['dropped_unsupported']} of {r['unsupported']} ({r['removed_pct']}%) |",
       f"| Supported by the page | {r['supported']} | kept {r['kept_supported']} of {r['supported']} ({r['kept_pct']}%) |", "",
       "## Test sets by kind",
       "Each item is one sentence an assistant might say, with its source urls, written by a separate writer who never saw the checker's prompts or code and checked every quote against the page snapshots. A keep item passes when every claim is kept (from a PDF, for the PDF kind); a remove item passes when nothing is kept (for a changed number, a kept claim that leaves out the changed number is fine).", ""]
HIST = json.load(open(os.path.join(ROOT, "data", "eval", "history", "summary.json")))   # earlier rounds, per kind
rounds = [("blind_v1", "round 1 blind, stopped after 47 items when the prompts changed, then tuning material"),
          ("blind_v2", "round 2 blind, scored once with the code of that time, then tuning material"),
          ("blind_v3", "round 3 blind, scored once with the code of that time, then tuning material"),
          ("blind_v4", "round 4 blind, scored once, then tuning material (shared evidence sentences with earlier sets)"),
          ("blind_v5", "round 5 blind, scored once, then tuning material"),
          ("blind_v6", "round 6 blind, scored once, then tuning material"),
          ("dev_v1", "dev, looked at freely while writing the prompts; today's code"),
          ("blind_v7", "final blind round, a seventh writer, no shared answer or evidence sentence, never used for tuning; today's code")]
cols = [(n, why, {k: (v["right"], v["total"]) for k, v in HIST[n].items()} if n in HIST else kind_rows(n)) for n, why in rounds]
cols = [c for c in cols if c[2]]
out.append("| Kind | " + " | ".join(n for n, _, _ in cols) + " |")
out.append("|---|" + "---|" * len(cols))
for k, label in NAMES.items():
    out.append(f"| {label} | " + " | ".join(f"{c[2][k][0]}/{c[2][k][1]}" if k in c[2] else "" for c in cols) + " |")
out += ["", *(f"- **{n}**: {why}." for n, why, _ in cols), ""]
notes = os.path.join(ROOT, "docs", "testing-notes.md")
if os.path.exists(notes):
    out += [open(notes).read().strip(), ""]
open(os.path.join(ROOT, "docs", "testing.md"), "w").write("\n".join(out))
print("wrote docs/testing.md")
