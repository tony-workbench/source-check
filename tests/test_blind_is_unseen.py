"""The scored blind set shares no item with the dev set or any set already used for tuning."""
import glob
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FINAL = os.environ.get("BLIND_SET", "blind_v7")


def items(path):
    return [json.loads(l) for l in open(path) if l.strip()]


def squash(text):
    return " ".join((text or "").lower().split())


def test_blind_set_is_new():
    final = items(os.path.join(ROOT, "tests", "blind", f"{FINAL}.jsonl"))
    seen = [it for p in glob.glob(os.path.join(ROOT, "tests", "dev", "*.jsonl")) + glob.glob(os.path.join(ROOT, "tests", "tuning", "*.jsonl"))
            for it in items(p)]
    assert final
    assert not {squash(i["answer"]) for i in final} & {squash(i["answer"]) for i in seen}, "an answer was used before"
    old = [squash(i.get("evidence")) for i in seen if i.get("evidence")]
    for it in final:            # no item may rest on a page sentence an earlier set already used
        e = squash(it.get("evidence"))
        assert not e or not any(e in o or o in e for o in old), f"{it['id']} reuses evidence from an earlier set"
