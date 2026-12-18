#!/bin/bash
# Logs every pre_verify payload it receives, and returns a continue directive on
# the first call only (so the test shows the continuation path works once).
LOG="${SPIKE_LOG:-/tmp/pre_verify_payloads.jsonl}"
payload="$(cat)"
printf '%s\n' "$payload" >> "$LOG"
if [ ! -f "${LOG}.continued" ]; then
  touch "${LOG}.continued"
  printf '%s\n' '{"action":"continue","message":"SPIKE-CONTINUE: confirm the tests you did not run."}'
fi
exit 0
