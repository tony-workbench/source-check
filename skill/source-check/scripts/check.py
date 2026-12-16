"""Full check with a model: python scripts/check.py "answer text" URL [URL ...]"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from source_check import check  # noqa: E402
from source_check.ask import reply_text  # noqa: E402

print(reply_text(check(sys.argv[1], sys.argv[2:], live=True)))
