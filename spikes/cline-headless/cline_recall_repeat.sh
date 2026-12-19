#!/bin/bash
# Run the check N times and count results. Background-safe; writes a summary file.
# usage: cline_recall_repeat.sh N [model]
N="${1:-5}"; MODEL="${2:-gemma4:26b}"
BASE=/private/tmp/cline-cli
: > "$BASE/repeat.log"
pass=0
for i in $(seq 1 "$N"); do
  echo "=== run $i $(date +%H:%M:%S)" >> "$BASE/repeat.log"
  "$BASE/cline_recall_check.sh" "$MODEL" >> "$BASE/repeat.log" 2>&1
  if [ $? -eq 0 ]; then pass=$((pass+1)); fi
done
echo "SUMMARY model=$MODEL runs=$N pass=$pass fail=$((N-pass))" >> "$BASE/repeat.log"
echo "DONE" >> "$BASE/repeat.log"
