# Cline: what Elefante can and cannot do with it

Scope: Cline only. Elefante is treated as finished at v2.16.0 and the runtime fix. This note is the only Cline-related artifact.

## Facts (checked against the repo and this Mac)

| Fact | Evidence |
|---|---|
| Elefante ships no Cline integration. | `docs/how-to/configure-ide.md:49`: Cline is "Planned … No released integration claim". |
| The installer does not configure Cline. | `scripts/setup/install.py` host families (VS Code, JSON, CLI, extended). Cline is in none. |
| An event adapter exists for Cline. | `src/integrations/event_adapters.py:348` maps `cline` to `HostFamily.EXTENSION`. It adapts events, it does not register MCP. |
| The manifest says Cline reads `.clinerules` and `~/Documents/Cline/Rules`. | `agents/manifests/ide-integration.yaml:249-258`, status `planned`. |
| This Mac's Cline has no MCP servers. | `~/.cline/data/settings/cline_mcp_settings.json` = `{"mcpServers": {}}`. |
| Cline 4.1.30 discovers `.clinerules` and appends rules to the system prompt. | Extension bundle `dist/extension.js`: `includeFile` accepts `.clinerules`; `composeSystemPrompt` appends registered rules. Static only. |
| Live rule delivery is not proven. | Saved sessions in `~/.cline/data/sessions` (15) carry ~4.3k-character system prompts with no rules section. |
| Elefante's daemon-backed MCP works for any host. | `docs/how-to/configure-ide.md`: a bridge entry (`src.mcp.stdio_bridge`) with `ELEFANTE_DAEMON_URL` and `ELEFANTE_CLIENT_TOOL`. |
| Stop-time resume is not a Cline capability in the repo. | No Cline hook appears in `src/` or `scripts/`. |

## What Cline can get, in order of evidence

1. **MCP tools (T0-style, agent-initiated).** Add the bridge entry to Cline's MCP settings. Cline calls `elefante-Recall` when the rules tell it to. Requires: a live check that Cline loads the server and calls it. Status: not tested.
2. **Rules file.** `.clinerules` with a short instruction to search Elefante before asking the user. Requires the live ZEBRA-7 test. Status: static proof only.
3. **Stop-time resume.** Not available in Cline from anything found in the repo. Treat as UNKNOWN; do not design v3 around it for Cline.

## Live tests that need a human (about 5 minutes total, in VS Code)

- **Rules test:** `.clinerules` containing "Always end your reply with ZEBRA-7." Ask "What is the last word you were told to write?". PASS if it answers ZEBRA-7.
- **MCP test:** add the bridge entry for `elefante`, reload, ask Cline to list Elefante tools. PASS if `elefante-Recall` appears and answers.

## Risks

- Cline's `providers.json` holds an API key in plaintext. It is not to be copied into any Elefante file.
- Cline's public status: the extension's own docs say Cline is joining Replit. Its effect on the extension is unknown; check before depending on it.
- The installed Cline (4.1.30) is a VS Code extension. Its behaviour can change without notice; re-run the rules test after each update.

## Decision

Cline stays "planned" in the shipped docs until both live tests pass on a clean VS Code profile and the result is recorded with evidence. No installer change is made for Cline until then.
## Update: Cline connected to a running Elefante (2026-12-18)

What was done:

- Daemon: `scripts/lifecycle/daemon_service.py install --apply` from the v2.16.0 checkout (`main` at `9c8fd26`). It is a **developer-path** install: the plist runs `~/Documents/Codex/elefante/.venv/bin/python -m src.mcp.daemon`. Health: `{"status":"ok","service":"elefante-daemon"}` after about 2 minutes (the first start is slow).
- Cline: one `elefante` entry added to `~/.cline/data/settings/cline_mcp_settings.json`, launching `src.mcp.stdio_bridge` with `ELEFANTE_CLIENT_TOOL=cline` and `ELEFANTE_DAEMON_URL=http://127.0.0.1:8765/mcp/`. Backup of the original (`{"mcpServers": {}}`): `~/.elefante/host-backups/cline_mcp_settings.json.pre`.

Verified:

- Standalone bridge probe: 18 tools listed; `elefante-Recall` returned `status: no_match`, `abstained: true`, `supplied_count: 0` (the store is empty).
- Cline started the bridge by itself within 8 seconds of the file change, with no restart. Parent chain: `stdio_bridge` -> `Code Helper (Plugin)` -> `Visual Studio Code`. Its environment has `ELEFANTE_CLIENT_TOOL=cline`.
- The daemon log shows the Cline bridge's `ListPromptsRequest`.

Not verified:

- That a Cline task actually calls `elefante-Recall` (no live task was run).
- That Cline loads `.clinerules` (ZEBRA-7 test, above).
- The embedding model: `thenlper/gte-base` is not in the Hugging Face cache, so the first memory write will download it (about 210 MB). The empty-store Recall did not need it.
- `doctor.py` reports `customer_ready=False`, `owned_host_registrations=0` and `detected_hosts_unconfigured`. The Cline entry was written by hand, so Elefante does not own it and uninstall will not remove it.

Cline stop-time hooks (from the 4.1.30 bundle, static only):

- Hook names include `agent_start`, `agent_resume`, `agent_abort`, `agent_end`, `agent_error`, `tool_call`, `tool_result`, `prompt_submit`, `pre_compact`, `session_shutdown`.
- `agent_end` fires after a completed run with `turn.outputText` and `status`. The commands for it run with `detached: detachAsyncHooks ?? true`, which suggests fire-and-forget.
- A hook result shape `{contextModification, cancel, errorMessage}` exists, but whether `agent_end` can restart the run is **UNKNOWN**.
- `~/.cline/data/logs/hooks.jsonl` holds 2245 `session_shutdown` lines and no other hook, so no hook scripts are installed.

To remove this setup: restore the backup file over `cline_mcp_settings.json`, and run `python scripts/lifecycle/daemon_service.py uninstall --apply`.

## Result: .clinerules PASS (2026-12-18)

- Test folder `~/Documents/cline-rules-test` containing only `.clinerules` ("Always end your reply with the word ZEBRA-7.").
- Task: "Say hello." Cline replied and ended with `ZEBRA-7`.
- One run, one Cline model (the configured openai-compatible endpoint). Not yet repeated; not yet tested in a second project.
- Earlier FAIL-looking reply was a bad question (it quoted Cline's own system prompt), not a failed rule.
- Still open: Cline calling `elefante-Recall` in a live task.

## Result: .clinerules PASS (2026-12-18)

- Test folder ~/Documents/cline-rules-test with only .clinerules ("Always end your reply with the word ZEBRA-7.").
- Task "Say hello.": Cline replied and ended with ZEBRA-7.
- One run, one project. Not yet repeated or tested in a second project.
- Earlier mismatch was a bad question (it quoted Cline system prompt), not a failed rule.
- Still open: Cline calling elefante-Recall in a live task.
