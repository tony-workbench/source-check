#!/usr/bin/env bash
# One command checks what a reader can check without a key: the tests, every saved model reply replayed
# through today's code, the recorded real run, the attack table, every published number, and no keys in the repo.
#   ./verify.sh     (after: pip install -r requirements.txt)
set -uo pipefail
cd "$(dirname "$0")"
# the project's own venv when there is one, else python3
if [ -z "${PYTHON:-}" ] && [ -x .venv/bin/python ]; then PY=.venv/bin/python; else PY="${PYTHON:-python3}"; fi
export SOURCE_CHECK_OFFLINE=1
passed=0; failed=0
check() {
  local what="$1"; shift
  if out="$("$@" 2>&1)"; then echo "ok    $what"; passed=$((passed + 1))
  else echo "FAIL  $what"; echo "$out" | tail -15 | sed 's/^/      /'; failed=$((failed + 1)); fi
}

check "tests: quote finding, numbers, attacks, blind set is new, saved replies replay, recorded run" "$PY" -m pytest -q
check "replay of the recorded real run" bash -c "'$PY' -m source_check demo | grep -q 'REMOVED'"
check "attack table matches docs/attacks.md" "$PY" - <<'PYEOF'
import re, subprocess, sys
out = subprocess.run([sys.executable, "-m", "source_check", "attack"], check=True, capture_output=True, text=True).stdout
doc = open("docs/attacks.md").read()
lines = [l for l in out.splitlines() if l.startswith(("blocked", "NOT blocked"))]
assert len(lines) == doc.count("\n| ") - 1, "row count differs"
for line in lines:
    m = re.match(r"(NOT blocked|blocked)\s+(.+?)  \((.*)\)$", line)
    assert m, line
    row = f"| {m[2]} | {'blocked' if m[1] == 'blocked' else '**not blocked**'} | {m[3]} |"
    assert row in doc, f"docs/attacks.md lacks: {row}"
PYEOF
check "published numbers match a fresh count" "$PY" - <<'PYEOF'
import json, subprocess, sys
before = json.load(open("data/proof.json"))
subprocess.run([sys.executable, "scripts/build_proof.py"], check=True, capture_output=True)
after = json.load(open("data/proof.json"))
assert before == after, "data/proof.json is out of date"
p, r = before, before["real"]
readme = open("README.md").read()
testing = open("docs/testing.md").read()
want = [f"Removed {r['removed_pct']}% of unsupported claims", f"kept {r['kept_pct']}% of supported ones",
        f"{r['dropped_unsupported']} of {r['unsupported']}", f"{r['kept_supported']} of {r['supported']}",
        f"{r['answers']} real answers", f"{p['attacks_blocked']} of {p['attacks']}", f"{p['blind_lowest_pct']:g}%",
        f"{p['blind_right']}/{p['blind_items']}"]
for text in want:
    assert text in readme, f"README does not show {text}"
for k, v in p["blind"].items():
    assert f"| {v['right']}/{v['total']} |" in testing, f"docs/testing.md lacks {k} {v}"
PYEOF
check "demo site uses the same run and numbers" bash -c "cmp -s data/run.json web/data/run.json && cmp -s data/proof.json web/data/proof.json"
check "skill folder carries the same library" bash -c "for f in skill/source-check/source_check/*.py; do cmp -s \"\$f\" \"source_check/\$(basename \$f)\" || exit 1; done"
check "no file over 1500 lines, repo under 20 MB" bash -c "! git ls-files -co --exclude-standard | xargs wc -l 2>/dev/null | grep -v ' total$' | awk '\$1 > 1500' | grep -q . && [ \$(git ls-files -co --exclude-standard | xargs du -ck 2>/dev/null | tail -1 | cut -f1) -lt 20480 ]"
check "no keys or seeds in the repo" bash -c "! git grep --untracked -nIE '(sk[-_][A-Za-z0-9]{20,}|[0-9a-f]{48,}|SEED=[^\$ ]+|Key [A-Za-z0-9]{20,})' -- . ':!verify.sh' ':!data/pages'"

echo
if [ "$failed" -eq 0 ]; then echo "ALL CHECKS PASSED ($passed)"; else echo "$failed FAILED, $passed passed"; exit 1; fi
