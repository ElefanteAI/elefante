# Elefante

<p align="center">
  <img src="docs/assets/Elefante Logo 1024 black 2.png" alt="Elefante" width="256">
</p>

**Private, local memory for the AI agents you already use.**

Elefante saves durable decisions, preferences, constraints, facts, and lessons
on your computer and gives your agent a small, relevant set when a task needs
prior context. It works beside VS Code, Cursor, Claude Code, Codex, and other
MCP-capable tools. Your agent does the work; Elefante only retrieves context or
saves what you explicitly ask.

**v2.18.1** — Current published release.

## Install

1. Download the macOS, Windows, or Linux installer from the
   [v2.18.1 release](https://github.com/ElefanteAI/elefante/releases/tag/v2.18.1),
   verify it against `SHA256SUMS`, and extract it.
2. On macOS, open `Install Elefante.command` (Control-click → Open if macOS
   asks). On Windows, open `Install Elefante.bat`. Administrator access and
   Terminal commands are not required. On Linux, run
   `chmod +x install.sh && ./install.sh`.
3. Choose your project folder, select the agents to connect, finish the checks,
   and restart your agent.

The installer includes the dashboard; no Git, Node.js, source checkout, or
browser extension is needed. Python 3.11–3.13 is reused if installed; otherwise
setup fetches a private Python 3.12.

ZIP installers are the supported download. Signed DMG/EXE packages appear only
when credential-gated notarization or Authenticode verification succeeds; no
unsigned substitute is published. See the [installation guide](docs/how-to/install.md)
for checksums, repair, upgrade, and uninstall.

**If installation fails:** read `.elefante-install-summary.txt`,
`.elefante-install-status.txt`, then `.elefante-install.log`. Do not delete the
data root or edit host configuration by guesswork.

## Verify the installation

The v2.18.1 installer has already checked the MCP connection and created a
baseline backup. Restart your agent, then:

1. Ask it to remember one real project rule.
2. In a later chat, ask a question that needs that rule and have the agent use
   Recall. Check that the answer uses it.
3. Ask your connected agent to open Elefante Home and use the browser window it
   opens. **Memory Intelligence → Library** shows the record; **Recover → Back
   up now** creates a verified backup. A bare visit to `localhost:8000` is
   read-only; action buttons stay disabled.

Ready status proves connection health, not answer quality. The
[five-minute demo](examples/README.md) walks through the same loop.

## The product loop

| Action | What you do | What Elefante does |
|---|---|---|
| **Remember** | Ask your agent to keep one durable fact, preference, decision, or lesson | Searches first; reports saved, existing, or blocked |
| **Recall** | Ask a real task question | Returns a small eligible context bundle, or abstains; never edits memory |
| **Correct** | Review outdated or conflicting knowledge | Plans and verifies edit, replace, archive, restore, resolve, or delete |

The AI tool continues to do the work. Elefante retrieves durable context before
or during a task and preserves verified outcomes only when you explicitly ask it
to write.

```text
Goal → Perceive → Plan → Act → Observe → Update → Repeat
          ↑                              ↓
     retrieve context              preserve verified outcomes
          └──────────── Elefante ────────────┘
```

A selected record does not prove an answer is good; you decide what is true.

## Documentation

| Need | Read |
|---|---|
| First steps | [Website guide](https://elefante.ai/docs) · [GitHub user guide](docs/README.md) · [Five-minute demo](examples/README.md) |
| Setup | [Installation](docs/how-to/install.md) · [Connect an agent](docs/how-to/configure-ide.md) |
| Dashboard and fixes | [Dashboard guide](docs/README.md#dashboard) · [Offline HTML reference](docs/how-to/view-dashboard.html) (download; GitHub shows source) · [Troubleshooting](docs/README.md#troubleshooting) |
| Reference | [Tools and prompts](docs/reference/tools.md) · [Architecture](docs/reference/architecture.md) · [Backup and rollback](docs/how-to/rollback.md) |

## DeepSeek Harness plugin

The [DeepSeek Harness plugin](packages/dsh-plugin/README.md) is a developer
preview, separate from the installer. It adds automatic recall and verified
Remember tools, but requires a daemon built from `main`; no published daemon
supports its full recall behavior yet.

## Release details

Published v2.18.1: 18 tools · 2 prompts · MCP 1.30.0. The daemon owns SQLite vectors
and Kuzu; memory, graph, media, and dashboard data stay local by default, with
no product telemetry. Developer-only Task Intelligence evaluation is not a
public product performance claim; see the
[advanced reference](docs/README.md#advanced-reference).

Licensed under the [Business Source License 1.1](LICENSE), converting to Apache
2.0 on 2029-02-10. During the BSL period the project is source-available, not
open source.

[Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [GitHub Releases](https://github.com/ElefanteAI/elefante/releases)
