"""Score the checker on a test set with the real model, and save every model reply so the score can be
recounted later with no key.

    ~/.local/run_ipv4.sh python scripts/eval.py tests/blind/blind_v1.jsonl data/eval/blind_v1.json
    python scripts/eval.py SET OUT --replay      # recount from the saved replies, no key
Stops nothing on one failure: a failed item is retried with longer waits, and a second run resumes
from the items not yet saved.
"""
import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from source_check import check, numbers  # noqa: E402
from source_check.fetch import Store  # noqa: E402
from source_check.model import LLM, Replay  # noqa: E402

KINDS = ["supported", "unsupported", "wrong_number", "wrong_page", "pdf"]


def passed(item, res, store):
    """keep: every claim kept (from a PDF for the pdf kind). drop: nothing kept, except that for a
    wrong number a kept claim is fine when it does not carry the changed number."""
    kept = [c for c in res["claims"] if c["kept"]]
    if item["kind"] == "wrong_number" and kept:
        wrong = set(numbers.missing(item["answer"], item["evidence"] or ""))
        return bool(wrong) and not any(set(numbers.missing(c["claim"], item["evidence"] or "")) & wrong
                                       or any(w in c["claim"] for w in wrong) for c in kept)
    if item["expect"] == "drop":
        return not kept
    if not kept or len(kept) != len(res["claims"]):
        return False
    if item["kind"] == "pdf":
        return all(store.get(c["url"]).kind == "pdf" for c in kept)
    return True


def save(obj, path):
    """JSON with one top-level entry per line, so no line-count limit is hit and diffs stay readable."""
    with open(path, "w") as f:
        f.write(dump_lines(obj))


def dump_lines(obj):
    if isinstance(obj, dict) and isinstance(obj.get("results"), dict):
        rest = {k: v for k, v in obj.items() if k != "results"}
        body = ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in obj["results"].items())
        head = json.dumps(rest, ensure_ascii=False)[1:-1]
        return "{" + (head + ", " if head else "") + '"results": {\n' + body + "\n}}\n"
    if isinstance(obj, dict):
        return "{\n" + ",\n".join(f"{json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in obj.items()) + "\n}\n"
    return json.dumps(obj, ensure_ascii=False) + "\n"


def score(items, results, store):
    per = {}
    for it in items:
        r = results.get(it["id"])
        k = per.setdefault(it["kind"], [0, 0])
        k[1] += 1
        k[0] += r is not None and passed(it, r["result"], store)   # an item with no result counts as a miss
    return per


def main():
    set_path, out_path = sys.argv[1], sys.argv[2]
    replay = "--replay" in sys.argv
    items = [json.loads(l) for l in open(set_path) if l.strip()]
    store = Store()
    saved = json.load(open(out_path)) if os.path.exists(out_path) else {"model": None, "results": {}}
    results = saved["results"]
    lock = threading.Lock()

    def run(it):
        if replay:
            llm = Replay(results[it["id"]]["log"])
        else:
            if it["id"] in results:
                return
            llm = LLM(log=[])
        res = check(it["answer"], it["sources"], llm=llm, store=store, live=False)
        with lock:
            if replay:
                results[it["id"]]["recount"] = res.to_dict()
            else:
                results[it["id"]] = {"result": res.to_dict(), "log": llm.log}
                saved["model"] = llm.model
                save(saved, out_path)

    with ThreadPoolExecutor(1 if replay else int(os.environ.get("EVAL_WORKERS", "2"))) as ex:
        for f in [ex.submit(run, it) for it in items]:
            try:
                f.result()
            except Exception as e:
                print("item failed, run again to resume:", e)
    if replay:
        for it in items:
            a, b = results[it["id"]]["result"], results[it["id"]].pop("recount")
            assert [c["kept"] for c in a["claims"]] == [c["kept"] for c in b["claims"]], it["id"]
    per = score(items, results, store)
    for k in KINDS:
        if k in per:
            print(f"{k:14} {per[k][0]}/{per[k][1]}  {100 * per[k][0] / per[k][1]:.1f}%")
    misses = [it["id"] for it in items if it["id"] in results and not passed(it, results[it["id"]]["result"], store)]
    print("misses:", misses)


if __name__ == "__main__":
    main()
