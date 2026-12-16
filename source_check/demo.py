"""Print the recorded real run (data/run.json): what each agent sent and what Source Check answered."""


def show(run):
    for s in run["steps"]:
        print(f"\n=== {s['id']} ({s['kind']}) ===")
        if s["kind"] == "CheckRequest":
            print(f"{s['from_model']} answered: {s['question']}\n  {s['answer']}\n")
            d = s["reply"]["data"]
            for c in d["claims"]:
                if c["kept"]:
                    where = c["url"] + (f", page {c['page']}" if c.get("page") else "")
                    print(f"  KEPT     {c['claim']}\n           \"{c['quote']}\" ({where})")
                    if c.get("header_shown"):
                        print(f"           page header: \"{c['header_shown']}\"")
                else:
                    print(f"  REMOVED  {c['claim']}\n           {c['reason']}")
            print(f"\nClean answer:\n{d['clean_answer']}")
        else:
            print(f"Sent: {s['says']}\n\nSource Check replied:\n{s['reply']}")
