"""Fetch every page listed in data/sources.json and save a text snapshot in data/pages/.

    ~/.local/run_ipv4.sh python scripts/snapshot.py [--only-missing]
Pages that cannot be fetched are reported and skipped; run again to retry only those.
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from source_check.fetch import FetchError, Store, fetch_live  # noqa: E402

store = Store()
only_missing = "--only-missing" in sys.argv
for s in json.load(open(os.path.join(ROOT, "data", "sources.json"))):
    if only_missing and store.get(s["url"]):
        continue
    for wait in (0, 5, 20):
        time.sleep(wait)
        try:
            page = fetch_live(s["url"])
            if len(page.clean) < 500:
                raise FetchError(f"only {len(page.clean)} characters of text")
            store.put(page, note=s["kind"])
            print(f"ok    {len(page.clean):>7}  {s['url']}")
            break
        except Exception as e:
            err = e
    else:
        print(f"FAIL  {s['url']}: {err}")
