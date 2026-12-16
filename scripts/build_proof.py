"""Count every published number again from the saved results and write data/proof.json.

Real answers: Source Check's verdicts (data/real/checked.json) against labels written by a separate labeler
who never saw them (data/real/labels.jsonl). Blind set: data/eval/blind_v*.json scored by scripts/eval.py rules.
"""
import glob
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from eval import KINDS, score  # noqa: E402

from source_check.fetch import Store  # noqa: E402
from tests.attacks import run_all  # noqa: E402

BLIND = os.environ.get("BLIND_SET", "blind_v7")


def real():
    checked = json.load(open(os.path.join(ROOT, "data", "real", "checked.json")))
    labels = {l["cid"]: l["label"] for l in map(json.loads, open(os.path.join(ROOT, "data", "real", "labels.jsonl")))}
    sup = uns = sup_kept = uns_dropped = 0
    for aid, v in checked.items():
        for k, c in enumerate(v["result"]["claims"]):
            lab = labels.get(f"{aid}-{k}")
            if lab == "supported":
                sup += 1
                sup_kept += c["kept"]
            elif lab == "unsupported":
                uns += 1
                uns_dropped += not c["kept"]
    return {"answers": len(checked), "claims": sup + uns, "supported": sup, "unsupported": uns,
            "kept_supported": sup_kept, "dropped_unsupported": uns_dropped,
            "removed_pct": round(100 * uns_dropped / uns), "kept_pct": round(100 * sup_kept / sup)}


def blind():
    items = [json.loads(l) for l in open(os.path.join(ROOT, "tests", "blind", f"{BLIND}.jsonl")) if l.strip()]
    res = json.load(open(os.path.join(ROOT, "data", "eval", f"{BLIND}.json")))["results"]
    per = score(items, res, Store())
    return {k: {"right": per[k][0], "total": per[k][1]} for k in KINDS}


def main():
    b = blind()
    rows = run_all()
    proof = {
        "real": real(),
        "blind_set": BLIND,
        "blind": b,
        "blind_items": sum(v["total"] for v in b.values()),
        "blind_right": sum(v["right"] for v in b.values()),
        "blind_lowest_pct": min(int(100 * v["right"] / v["total"] * 10) / 10 for v in b.values()),
        "attacks": len(rows),
        "attacks_blocked": sum(ok for _, ok, _ in rows),
        "pages": len(Store().index),
    }
    json.dump(proof, open(os.path.join(ROOT, "data", "proof.json"), "w"), indent=1)
    print(json.dumps(proof, indent=1))


if __name__ == "__main__":
    main()
