"""Ask other models real questions and save their answers, to measure Source Check on answers it did not write.

None of them is the checker's own model. Each question is answered twice by two different models: once from memory (as a plain chatbot answers) and
once with the source page in the prompt (as a retrieval agent answers).
    ~/.local/run_ipv4.sh python scripts/real_answers.py      # resumes: answered pairs are skipped
"""
import base64
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from openai import OpenAI  # noqa: E402

from source_check.fetch import Store  # noqa: E402

OUT = os.path.join(ROOT, "data", "real", "answers.jsonl")


def clients():
    fal = base64.b64decode(os.environ["FAL_KEY_B64"]).decode().strip()
    f = OpenAI(api_key=fal, base_url="https://fal.run/openrouter/router/openai/v1",
               default_headers={"Authorization": "Key " + fal}, timeout=120)
    o = OpenAI(api_key=os.environ["OPENROUTER_API_KEY"], base_url="https://openrouter.ai/api/v1", timeout=120)
    return [("google/gemini-4-hydrogen", f), ("meta-llama/llama-4-maverick", f),
            ("nvidia/nemotron-3-ultra-550b-a55b:free", o), ("openai/gpt-4.1-mini", f)]


def ask(c, model, prompt):
    for wait in (0, 5, 20, 60):
        time.sleep(wait)
        try:
            r = c.chat.completions.create(model=model, messages=[{"role": "user", "content": prompt}], max_tokens=4000)
            t = (r.choices[0].message.content or "").strip()
            if t:
                return t
        except Exception as e:
            print("retry", model, type(e).__name__)
    raise RuntimeError(f"{model} gave no answer")


def main():
    qs = json.load(open(os.path.join(ROOT, "data", "real", "questions.json")))
    done = {(d["qid"], d["mode"]) for d in map(json.loads, open(OUT))} if os.path.exists(OUT) else set()
    models, store = clients(), Store()
    for i, q in enumerate(qs):
        for j, mode in enumerate(("memory", "with_page")):
            if (i, mode) in done:
                continue
            name, c = models[(i + j * 2) % len(models)]
            if mode == "memory":
                prompt = f"{q['q']}\nAnswer in 3 to 5 sentences of plain prose with specific facts and numbers. No lists, no markdown."
            else:
                page = "\n\n".join(store.get(u).clean[:12000] for u in q["sources"])
                prompt = (f"Use the page text below to answer: {q['q']}\nAnswer in 3 to 5 sentences of plain prose with "
                          f"specific facts and numbers. No lists, no markdown.\n\nPage text:\n{page}")
            ans = ask(c, name, prompt)
            with open(OUT, "a") as f:
                f.write(json.dumps({"qid": i, "id": f"q{i:02d}-{mode}", "question": q["q"], "model": name, "mode": mode,
                                    "answer": ans, "sources": q["sources"]}, ensure_ascii=False) + "\n")
            print("ok", i, mode, name)


if __name__ == "__main__":
    main()
