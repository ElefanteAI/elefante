#!/bin/bash
# One headless run: does Cline call elefante-Recall when .clinerules tells it to?
# Isolated sandbox. Never touches ~/.cline or the VS Code Cline.
# usage: cline_recall_check.sh [model]   (default gemma4:26b, an Ollama model with tool support)
# Prints one PASS/FAIL line per check, then a final RESULT line. Exit 1 on any FAIL.
set -u
export HOME=/Users/m4pro
export CLINE_TRUST_WORKSPACE=1
BASE=/private/tmp/cline-cli
CLI=$BASE/run/node_modules/.bin/cline
S=$BASE/sandbox
PROJ=$BASE/proj
MODEL="${1:-gemma4:26b}"
DLOG=/Users/m4pro/.elefante/logs/daemon.err.log
REAL=/Users/m4pro/.cline/data/settings/cline_mcp_settings.json
fail=0
check() { if [ "$2" = "yes" ]; then echo "PASS  $1"; else echo "FAIL  $1"; fail=1; fi; }

h_before=$(shasum -a 256 "$REAL" | cut -c1-16)
curl -s -m 5 http://127.0.0.1:8765/health | grep -q '"status":"ok"' && d=yes || d=no
check "daemon healthy" $d

"$CLI" auth openai-compatible -k ollama -m "$MODEL" -b http://127.0.0.1:11434/v1 --data-dir "$S" >/dev/null 2>&1

mkdir -p "$PROJ"
cat > "$PROJ/.clinerules" <<'RULES'
Rule: for any question about my preferences or past decisions, do exactly two steps and nothing else.
Step 1: call the elefante-Recall tool with my full question as the question argument.
Step 2: reply with only the status word the tool returned. Do not read files. Do not run commands.
RULES

n0=$(grep -c 'CallToolRequest' "$DLOG")
timeout 280 "$CLI" --config "$BASE/home" --data-dir "$S" -c "$PROJ" --yolo --timeout 240 'What testing framework do I prefer for this project?' > "$BASE/check.out" 2>&1
n1=$(grep -c 'CallToolRequest' "$DLOG")

[ "$n1" -gt "$n0" ] && c=yes || c=no
check "daemon saw a new tool call from Cline" $c

latest=$(ls -t "$S"/sessions/*/*.messages.json 2>/dev/null | head -1)
python3 "$BASE/parse_session.py" "$latest" > "$BASE/check.parse"
cat "$BASE/check.parse"
grep -q 'used_recall=True' "$BASE/check.parse" && u=yes || u=no
grep -q 'no_match=True' "$BASE/check.parse" && nm=yes || nm=no
grep -q 'other_tools=0' "$BASE/check.parse" && o=yes || o=no
check "tool call was elefante-Recall" $u
check "result was no_match (empty store)" $nm
check "Cline used no other tools (no exploring)" $o

h_after=$(shasum -a 256 "$REAL" | cut -c1-16)
[ "$h_before" = "$h_after" ] && r=yes || r=no
check "real Cline settings unchanged" $r
if [ "$fail" = 0 ]; then echo "RESULT PASS"; else echo "RESULT FAIL"; fi
exit $fail
