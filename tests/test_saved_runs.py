"""Every saved model reply, fed back through today's code, gives the same verdicts: the published numbers
come from this code, not from an older version. Runs with no key and no network (page snapshots)."""
import glob
import json
import os

import pytest

from source_check import check
from source_check.model import Replay

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _pairs():
    for path in sorted(glob.glob(os.path.join(ROOT, "data", "eval", "*.json"))):
        name = os.path.basename(path)[:-5]
        sets = glob.glob(os.path.join(ROOT, "tests", "*", f"{name}.jsonl"))
        items = {json.loads(l)["id"]: json.loads(l) for l in open(sets[0]) if l.strip()}
        for iid, saved in json.load(open(path))["results"].items():
            yield name, items[iid]["answer"], items[iid]["sources"], saved
    real = os.path.join(ROOT, "data", "real", "checked.json")
    if os.path.exists(real):
        answers = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(ROOT, "data", "real", "answers.jsonl"))}
        for aid, saved in json.load(open(real)).items():
            yield "real", answers[aid]["answer"], answers[aid]["sources"], saved


CASES = list(_pairs())


@pytest.mark.parametrize("name,answer,sources,saved", CASES, ids=[f"{c[0]}-{i}" for i, c in enumerate(CASES)])
def test_saved_replies_give_the_same_verdicts(name, answer, sources, saved):
    r = check(answer, sources, llm=Replay(saved["log"]), live=False)
    was = saved["result"]["claims"]
    assert [(c.claim, c.kept, c.quote) for c in r.claims] == [(c["claim"], c["kept"], c["quote"]) for c in was]


def test_recorded_run_replays():
    run = json.load(open(os.path.join(ROOT, "data", "run.json")))
    step = next(s for s in run["steps"] if s["id"] == "check")
    r = check(step["answer"], step["sources"], llm=Replay(run["model_log"]), live=False)
    assert [(c.claim, c.kept, c.quote) for c in r.claims] == \
        [(c["claim"], c["kept"], c["quote"]) for c in step["reply"]["data"]["claims"]]
