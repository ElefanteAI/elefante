# Headless Cline test: does Cline call `elefante-Recall`?

Status: **PASS for the call, FAIL for obedience to "stop"** (5 runs, one model). No human needed.

## How it runs

- Cline CLI 3.0.77 (`npm install cline@3.0.77`), the same engine family as the VS Code extension, run in an isolated sandbox with `--data-dir`. The real `~/.cline` settings hash was unchanged before and after every run.
- Model: `gemma4:26b` through Ollama's OpenAI-compatible endpoint (`http://127.0.0.1:11434/v1`). It is a tool-capable local model; it is **not** the model the user's VS Code Cline uses.
- MCP: one `elefante` entry (the stdio bridge, `ELEFANTE_CLIENT_TOOL=cline-cli-test`) in the sandbox's `cline_mcp_settings.json`.
- Rule: a `.clinerules` file telling Cline to call `elefante-Recall` first and reply with the status word.
- Prompt: "What testing framework do I prefer for this project?" The store is empty, so the expected tool result is `no_match`.
- Flags: `--yolo`. Without it the CLI refuses MCP tool calls ("requires approval in a TTY session"), and `autoApprove` in the settings file did not change that.

## Results (5 runs)

| Check | Result |
|---|---|
| Daemon saw a new tool call from Cline | 5/5 |
| First tool called was `elefante-Recall` | 5/5 |
| Tool result was `no_match` | 5/5 |
| Cline stopped after the answer (no other tools) | 0/5 (4 to 9 extra tool calls per run) |

## What this means

- The mechanism works: a `.clinerules` file makes a Cline agent look up Elefante before anything else, through the bridge, with the right client label path.
- A local 26B model does not obey "do nothing else". That is a model-discipline problem, not an Elefante problem. It matters for v3 only if the design needs the agent to stop.
- Earlier attempts with `llama3.1:8b` only wrote the tool call as text and never executed it (daemon count unchanged), so small models may not work.

## Not proven

- The same behaviour in the VS Code Cline with the user's own model.
- `ELEFANTE_CLIENT_TOOL` as seen by the daemon (the daemon log does not print it; provenance is stored with writes, and no write was made).
- Behaviour with a populated store (only `no_match` was exercised).

## Re-run

`spikes/cline-headless/cline_recall_check.sh [model]` runs one pass. `cline_recall_repeat.sh N [model]` repeats it. Both expect the sandbox at `/private/tmp/cline-cli` (not committed).
