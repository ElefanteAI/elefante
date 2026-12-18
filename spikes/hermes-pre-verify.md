# Spike: does Hermes auto-resume after an edit turn (`pre_verify`)?

Status: **MECHANISM PROVEN (Hermes 1.0.2, scratch home). Message delivery not isolated.**

## Test setup

- Scratch `HERMES_HOME` (not the live profile). Live config and allowlist are unchanged.
- Hook: `spikes/pre_verify_probe.sh` logs its stdin, and returns `{"action":"continue","message":...}` on the first call only.
- Model: local Ollama `llama3.1:8b` through Hermes' `custom` provider.
- Consent: granted with `--accept-hooks` in the scratch home only.
- Turn: `hermes chat --oneshot -t file`, asked to change `x = 1` to `x = 2` in `app.py` with an absolute path.

## Evidence (raw log: `spikes/hermes-pre-verify-payloads.jsonl`)

| call | attempt | coding | changed_paths | final_response |
|---|---|---|---|---|
| 1 | 0 | false | `…/work/app.py` | `DONE` |
| 2 | 1 | false | `…/work/app.py` | `The test that was not run is a standard linter…` |

- `app.py` ended as `x = 2`.
- Hermes called `pre_verify` a second time with `attempt: 1` after the first call returned a continue directive. The turn continued and produced one more reply.

## Not proven

- That the second reply came from my directive text. The turn output does not contain `SPIKE-CONTINUE`, and the agent log does not record the directive. The second call proves the continuation path ran; it does not prove which text was delivered.
- The first run failed on a relative path (`/Users/m4pro/app.py`). The successful run used an absolute path.
- `coding: false` for this run. The coding branch is untested.
- Hermes CLI 1.0.2 only. The app bundle (1.0.6) is untested.

## Consequence for v3

- Hermes can continue a turn after a file edit, with a bounded count (`max_verify_nudges`, default 3).
- It does not cover non-edit turns, which is the case most stops fall into. That gap is recorded in the v3 capability matrix.

## Next test to close the gap

Use a unique marker in the directive (for example `ZEBRA-7`), and check the second reply for it. That isolates delivery.
