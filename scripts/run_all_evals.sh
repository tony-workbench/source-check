#!/usr/bin/env bash
# Long live run: score every set and every real answer with the real model, one call at a time, resuming
# after any failure until nothing is left. Usage: ~/.local/run_ipv4.sh scripts/run_all_evals.sh SET...
cd "$(dirname "$0")/.."
PY=.venv/bin/python
for set in "$@"; do
  name=$(basename "$set" .jsonl)
  for round in $(seq 1 40); do
    out=$(EVAL_WORKERS=1 $PY scripts/eval.py "$set" "data/eval/$name.json" 2>&1)
    echo "$out" | grep -q "item failed" || { echo "$name complete"; echo "$out" | tail -7; break; }
    echo "$name round $round: some items failed, resuming in 120 s"; sleep 120
  done
done
for round in $(seq 1 40); do
  out=$(EVAL_WORKERS=1 $PY scripts/real_check.py 2>&1)
  echo "$out" | grep -q "failed, run again" || { echo "real answers complete"; break; }
  echo "real round $round: resuming in 120 s"; sleep 120
done
