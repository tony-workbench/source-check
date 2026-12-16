"""Run Source Check on every real answer in data/real/answers.jsonl (real model, saved page snapshots),
save each result with its model replies, and write the claims for an independent labeler.

    ~/.local/run_ipv4.sh python scripts/real_check.py     # resumes from answers not yet checked
Writes data/real/checked.json and data/real/claims_to_label.jsonl (claims only, no verdicts).
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from source_check import check  # noqa: E402
from source_check.model import LLM, parse  # noqa: E402
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from eval import save  # noqa: E402

OUT = os.path.join(ROOT, "data", "real", "checked.json")
LABEL = os.path.join(ROOT, "data", "real", "claims_to_label.jsonl")


def main():
    answers = [json.loads(l) for l in open(os.path.join(ROOT, "data", "real", "answers.jsonl"))]
    done = json.load(open(OUT)) if os.path.exists(OUT) else {}
    lock = threading.Lock()

    old = json.load(open(os.environ["REUSE_SPLITS"])) if os.environ.get("REUSE_SPLITS") else {}

    class SameSplit(LLM):
        """Answers the split prompt from an earlier run (so the claims stay the ones already labeled); every
        other prompt goes to the model."""
        def __init__(self, saved):
            super().__init__(log=[])
            self.saved = {e["prompt"]: e["reply"] for e in saved if e["prompt"].startswith("Split the answer")}

        def __call__(self, prompt):
            if prompt in self.saved:
                self.log.append({"prompt": prompt, "reply": self.saved[prompt]})
                return parse(self.saved[prompt])
            return super().__call__(prompt)

    def run(a):
        if a["id"] in done:
            return
        llm = SameSplit(old[a["id"]]["log"]) if a["id"] in old else LLM(log=[])
        r = check(a["answer"], a["sources"], llm=llm, live=False)
        with lock:
            done[a["id"]] = {"result": r.to_dict(), "log": llm.log}
            save(done, OUT)
        print("ok", a["id"], r.to_dict()["kept"], r.to_dict()["dropped"])

    with ThreadPoolExecutor(int(os.environ.get("EVAL_WORKERS", "2"))) as ex:
        for f in [ex.submit(run, a) for a in answers]:
            try:
                f.result()
            except Exception as e:
                print("failed, run again to resume:", e)
    with open(LABEL, "w") as f:
        for a in answers:
            if a["id"] not in done:
                continue
            for k, c in enumerate(done[a["id"]]["result"]["claims"]):
                f.write(json.dumps({"cid": f"{a['id']}-{k}", "claim": c["claim"], "sources": a["sources"]},
                                   ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
