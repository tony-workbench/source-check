"""Copy the library into the skill folder, so skill/source-check/ works on its own when an agent loads it.
verify.sh checks the copy matches."""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DST = os.path.join(ROOT, "skill", "source-check", "source_check")
FILES = ["__init__.py", "check.py", "fetch.py", "model.py", "numbers.py", "text.py", "ask.py"]
if os.path.isdir(DST):
    shutil.rmtree(DST)
os.makedirs(DST)
for f in FILES:
    shutil.copy(os.path.join(ROOT, "source_check", f), os.path.join(DST, f))
print("copied", len(FILES), "files")
