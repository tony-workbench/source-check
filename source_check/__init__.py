"""Source Check: every claim in an answer backed by the exact sentence it came from.

    from source_check import check
    r = check(answer_text, ["https://en.wikipedia.org/wiki/Golden_Gate_Bridge"])
    r.kept      # claims with url and quote
    r.dropped   # claims with the reason
    r.clean_answer()
"""
from .check import Claim, Result, check, verify_quotes

__all__ = ["check", "verify_quotes", "Claim", "Result"]
