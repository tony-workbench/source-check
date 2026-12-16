"""A scripted stand-in for the model, so code guarantees can be tested with no key.
It answers each of the three prompts from fixed lists, playing a model that may have been fooled."""
from source_check.model import JUDGE, PROPOSE, SPLIT


class Scripted:
    def __init__(self, claims, quotes=None, verdict="yes"):
        self.claims = claims                  # [{"claim", "span", "cited_url"}]
        self.quotes = quotes or []            # [{"id", "url", "quote"}]
        self.verdict = verdict                # what the judge says for every claim it is asked about
        self.asked_judge = []

    def __call__(self, prompt):
        if prompt.startswith(SPLIT[:30]):
            q = {x.get("id"): x for x in self.quotes}
            return {"claims": [{**c, "quote": q.get(i, {}).get("quote"), "url": q.get(i, {}).get("url")}
                               for i, c in enumerate(self.claims)]}
        if prompt.startswith(PROPOSE[:30]):
            return {"quotes": self.quotes}
        if prompt.startswith(JUDGE[:30]):
            ids = [int(line.split(":")[0].split()[1]) for line in prompt.splitlines() if line.startswith("Claim ")]
            self.asked_judge += ids
            return {"verdicts": [{"id": i, "supports": self.verdict, "why": "scripted"} for i in ids]}
        raise AssertionError("unexpected prompt")
