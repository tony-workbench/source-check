"""python -m source_check check|verify|demo|attack|serve|address|stats"""
import argparse
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _read(arg):
    return sys.stdin.read() if arg == "-" else (open(arg).read() if os.path.exists(arg) else arg)


def main():
    ap = argparse.ArgumentParser(prog="source_check")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check an answer against its sources (needs a model key)")
    c.add_argument("answer", help="the answer text, a file holding it, or - for stdin")
    c.add_argument("sources", nargs="+", help="urls of web pages or PDFs")
    c.add_argument("--json", action="store_true", help="print the full result as JSON")
    v = sub.add_parser("verify", help="code only, no model: are these quotes on these pages?")
    v.add_argument("claims", help='JSON file or - : [{"claim", "quote", "url"}]')
    d = sub.add_parser("demo", help="replay the recorded real run, no key needed")
    d.add_argument("--run", default=os.path.join(ROOT, "data", "run.json"))
    sub.add_parser("attack", help="try to get an unsupported claim kept")
    s = sub.add_parser("serve", help="run the Fetch.ai agent")
    s.add_argument("--local", action="store_true", help="local endpoint instead of the Agentverse mailbox")
    sub.add_parser("address", help="print the agent address for SOURCE_CHECK_SEED")
    sub.add_parser("stats", help="checks served and callers")
    a = ap.parse_args()
    if a.cmd == "check":
        from .ask import reply_text
        from .check import check
        r = check(_read(a.answer), a.sources)
        print(json.dumps(r.to_dict(), indent=1, ensure_ascii=False) if a.json else reply_text(r))
    elif a.cmd == "verify":
        from .check import verify_quotes
        print(json.dumps(verify_quotes(json.loads(_read(a.claims)), None), indent=1, ensure_ascii=False))
    elif a.cmd == "demo":
        from .demo import show
        show(json.load(open(a.run)))
    elif a.cmd == "attack":
        sys.path.insert(0, ROOT)
        from tests.attacks import run_all
        rows = run_all(verbose=True)
        sys.exit(0 if sum(ok for _, ok, _ in rows) >= len(rows) - 1 else 1)
    elif a.cmd == "serve":
        from .agent import build
        build(local=a.local).run()
    elif a.cmd == "address":
        from uagents.crypto import Identity
        print(Identity.from_seed(os.environ["SOURCE_CHECK_SEED"], 0).address)
    elif a.cmd == "stats":
        import sqlite3
        db = sqlite3.connect(os.environ.get("SOURCE_CHECK_DB", "source_check.db"))
        n, callers = db.execute("SELECT COUNT(*), COUNT(DISTINCT caller) FROM calls").fetchone()
        print(json.dumps({"checks": n, "callers": callers}))


if __name__ == "__main__":
    main()
