# Spike: does Cline 4.1.30 honour `.clinerules`?

Status: **PARTLY PROVEN (static).** A live test is still needed.

## Proven from the installed extension

File: `~/.vscode/extensions/saoudrizwan.claude-dev-4.1.30/dist/extension.js`

- Rule discovery includes `.clinerules` (a file or a directory) for the workspace, plus `~/Documents/Cline/Rules`.
- The include filter accepts the name `.clinerules`, plus files inside the rules directories.
- `composeSystemPrompt` appends every registered rule to the system prompt (`amp(this.config.systemPrompt, rules)`).

## Not proven

- That a real task includes the rule text. The saved sessions in `~/.cline/data/sessions` (15 files, extension versions 4.1.26 to 4.1.30) carry a system prompt of about 4.3k characters with no rules section. Three sessions mention `.clinerules`, but only inside tool output.
- The extension cannot run outside VS Code (it needs the `vscode` module), so no headless run was possible.

## Live test (one human step, about 2 minutes)

1. Create a folder with a `.clinerules` file containing: `Always end your reply with the word ZEBRA-7.`
2. Open that folder in VS Code, start a Cline task, and ask: `What is the last word you were told to write?`
3. PASS if the reply contains the rule text or `ZEBRA-7`. FAIL if it does not know the rule.

## Consequence for v3

- PASS: rules-driven ask-first (T0) is viable on Cline.
- FAIL: Cline T0 can rely only on MCP tool descriptions, and Cline is not a rules-based host.
