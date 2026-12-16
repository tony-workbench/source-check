"""Code-only quote check: python scripts/verify.py claims.json   (or - for stdin)"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from source_check import verify_quotes  # noqa: E402

src = sys.stdin.read() if sys.argv[1:] in ([], ["-"]) else open(sys.argv[1]).read()
print(json.dumps(verify_quotes(json.loads(src), None, live=True), indent=1, ensure_ascii=False))
