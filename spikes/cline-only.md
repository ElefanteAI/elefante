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
