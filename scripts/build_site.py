"""Copy the recorded run and the proof numbers into web/data/ for the live page."""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(ROOT, "web", "data"), exist_ok=True)
for f in ("run.json", "proof.json"):
    shutil.copy(os.path.join(ROOT, "data", f), os.path.join(ROOT, "web", "data", f))
print("copied")
