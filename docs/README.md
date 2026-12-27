# Elefante User Guide

> **v2.18.1** · Published user documentation.

Elefante gives your AI agent relevant memories for the task at hand: decisions,
preferences, constraints, facts, and lessons you chose to keep. Your agent still
does the work and writes the answer; Elefante supplies context and does not
answer questions or save every conversation.

Use your connected agent for everyday work and Elefante Home to inspect and
protect memory. Home does not need to stay open.

**New here?** Start with the [five-minute demo](../examples/README.md). For the
browser version, see [elefante.ai/docs](https://elefante.ai/docs); this page is
the versioned GitHub copy.

## First use

### 1. Install and connect your agent

Follow [Install Elefante](how-to/install.md) for your OS, using the published
installer ZIP (not GitHub's **Code → Download ZIP**). The installer includes the
dashboard; Git, Node.js, and a source checkout are not required.

During setup, choose the folder whose memories should stay separate. Then
restart your agent and ask it to check Elefante's status. Elefante connects
through MCP, the protocol between your agent and the local memory service.

Released adapters: VS Code, Cursor, Kiro, Gemini CLI, Claude Code, Codex,
OpenClaw, Zed, and Continue. Preview: Cline, Hermes Agent, Grok CLI, Pi,
DeepSeek Harness, IBM Bob, and Antigravity. No host is required; the installer
connects only what you select. See [Configure a host](how-to/configure-ide.md).

A **project** is a memory-isolation boundary, not a scan or import. Registering
a folder does not scan its files or import conversations. Browse memories
across projects. Search, edits, and default Recall need one active project.
The DSH developer-preview plugin explicitly opts into meaning-first Recall,
where project/workspace is a relevance clue rather than a hard boundary, and
can transparently register an approved Remember's workspace. Other clients keep
the default strict boundary unless they explicitly request meaning mode.

### 2. Remember one real decision

Ask your connected agent to save one real rule or decision. The
[five-minute demo](../examples/README.md) has a complete example. Check the
result: saved, already found, or blocked? A request to remember is not proof of
a write. Elefante Home's **Home → Remember** runs the same verified flow.

### 3. Check that the memory helps a task

In a later chat, ask a question that needs that decision and have the agent use
Recall. Inspect the selected memory and the answer: a returned record or green
status does not prove the agent used it well.

In Home's **Recall** tab, enter the question and select **Run Recall Check**;
open a returned record to read it. If a known memory is missing, see
[Troubleshooting](#troubleshooting); an empty result is not always correct
abstention.

### 4. Open Home and protect your work

Ask your connected agent to open Elefante Home and use the browser window it
opens; a bare `localhost:8000` visit is read-only, with action buttons disabled.
Use **Memory Intelligence → Library** to inspect stored records and
**Recover → Back up now** to create a verified backup. Read the receipt; seeing
**Ready** is not a substitute.

## Everyday use

| Your need | What to do | What should happen |
|---|---|---|
| Keep something useful | Ask your agent to **Remember** one durable decision, preference, constraint, or lesson | It searches first, then saves, matches, or blocks; inspect the result |
| Use prior knowledge now | Ask a real task question and have your agent use **Recall** | Relevant eligible context, or an explicit no-match/blocked result |
| Fix outdated knowledge | Open the record in **Memory Intelligence** and choose a correction | Review the plan, confirm it, inspect the verified result |
| Protect or recover data | Use **Recover** in Home | Completion only when the checks pass |

Do not store passwords, API keys, access tokens, hidden reasoning, or full
transcripts. Read-only Recall never edits memory; memory sent to your agent is
subject to that provider's policies.

## Dashboard

Home is a maintenance tool, not a chat window. Browsing reads a **snapshot**—an
inspection copy; named actions use a short-lived local control session. Open
Home through your agent for controls.

An **operation receipt** reports what happened and which checks passed. Managed
changes, backups, and restores should finish with `VERIFIED_COMPLETE`; otherwise
read the failure. **Reload snapshot** rereads the same snapshot, not live
stores. **Current** is snapshot age, not accuracy. **Light / Dark** only changes
appearance. If controls expire, use **Reconnect Home** and retry or review a
fresh plan; interrupted operations are not repeated automatically.

### Home

Memory counts, review signals, the active project boundary, and recovery
evidence. **Recommended next → Continue** opens the matching task (Review
queue, Recall).

“Review 10 direct signals” means ten records with health or lifecycle
information worth a look—not ten false memories. Ready means available, not
useful.

### Recall

Confirm the scope, enter a real question, and select **Run Recall Check**. It
selects supporting memories; it does not answer or save your question. It needs
connected controls, an active project, and a nonblank question.

| Result | Meaning | Your next step |
|---|---|---|
| Bundle supplied | Memories were selected | Judge whether they help the task |
| No memories selected | Nothing qualified | Open **Inspect available memories** if you expected a match |
| Blocked | A conflict or governance rule stopped delivery | Read the reason and affected knowledge first |
| Unavailable | The check could not complete | Check connection; not a successful no-match |

Unavailable proves nothing about Recall. Missing counts are not zero; a missing
or invalid verification time stays **Not verified**.

### Memory Intelligence

**Library** browses snapshot memories across projects. **Review** shows records
with health or lifecycle signals. Select a row for its content, source, scope,
lifecycle, and relationships.

- **Snapshot search** finds text after two characters; it is not governed
  Recall. Zero should mean zero rows.
- **Filter memories** narrows the list; clear it when a record seems missing.
- **Edit** fixes wording; **Replace** adds newer knowledge and preserves the old
  version.
- **Archive** removes Recall eligibility without deleting; **Restore** works
  for a manually archived record not superseded.
- **Verified Resolve** handles a represented conflict pair; you choose the
  authoritative memory.
- **Delete permanently** verifies erasure after confirmation; earlier backups
  may still hold it.

Available actions depend on the record and active project. **At risk** is a
review signal, not an order to delete; leave correct records unchanged.

### Connections

**Topics** groups memories by subject. **Vitality** shows maintenance scores—not
truth or usefulness. **Decision Graph** follows explicit stored relationships;
similar wording does not create one, and an empty graph can be correct. This
view is read-only.

### Projects

Register project folders and review older unassigned memories before assigning
them; do not guess ownership. Select **Use for actions** beside the intended
project; **Current scope** confirms the session boundary. Changing projects
clears the old Recall question and receipt but does not move memories. Global
browsing does not authorize global Recall.

### Recover

**Check health** diagnoses without repairing. **Back up now** creates and
verifies a local backup. **Restore** asks you to confirm a plan and replaces
stored state; do not use it as a casual test. **Support report** shows the
contents of a local, privacy-safe ZIP, then creates it; the ZIP is never sent
anywhere. Read every receipt. Repair, update, rollback, and uninstall use the
official package, not dashboard buttons.

### Session Intelligence

Open **Home → Advanced**. This is a report, not a collection control. After
explicit permission, Elefante records local MCP activity and token estimates
without prompts, transcripts, or responses.

- **Recorded events** counts activity (including failed and blocked calls), not
  completed tasks. Refreshing adds no event.
- **Usage cost** needs complete provider-reported usage and matching rates.
  Estimates stay separate; **Unavailable** is not free.
- **Task result** needs outcome evidence; **Not verified** means no useful
  result is demonstrated.
- **Usage details** expands counts, coverage, times, and limits. **Suggestions**
  are provisional, not verified.

Use the [existing local controls](reference/token-intelligence.md#existing-local-controls)
for permission, export, retention, and deletion. This activity is separate from
Library memories.

## All released features

Every released feature preserves useful knowledge, selects it safely, or helps
you inspect and protect it. Optional features do not run just because they
exist.

| Area | What it does |
|---|---|
| **Remember and Recall** | Searches before writing; stores attributable records; returns a bounded bundle or an explicit no-match, blocked, or unavailable result |
| **Correction and safety** | Verifies Edit, Replace, Archive, Restore, Resolve, and deletion; unsafe conflicts can be withheld |
| **Project isolation** | Keeps new memory, Search, and default Recall inside one active project; never scans or imports the folder. DSH preview Recall opts into meaning-first selection and approved workspace auto-registration |
| **Recovery and inspection** | Health checks, verified backup and restore, support report, Library, Topics, Vitality, Decision Graph |
| **Session Intelligence and Distiller** | Opt-in metadata-only usage evidence; foreground Distiller processes supported session files and stores nothing unless enabled |
| **Advanced operations** | Team Sync (signed, scope-bound, explicit allowlist, no cloud transport), local media (no OCR, transcription, analysis, or upload), private host events, Context and Sessions, task graph, ETL, directives |

The published interface exposes 18 tools and 2 prompts. Most users work in
natural language; see the [tool reference](reference/tools.md) for parameters,
contracts, and limits.

## Troubleshooting

| What you see | What to check first |
|---|---|
| The local page will not open | Confirm the install and ask your agent to open Home; use the [installation checks](how-to/install.md#4-verify-the-installation) if it still fails |
| Action buttons are disabled | Open Home through your agent; a bare `localhost:8000` visit is read-only. If controls expired, use **Reconnect Home** and retry; a read-only snapshot is not a reason to reinstall |
| The agent does not list Elefante tools | Restart the agent; confirm the host uses `src.mcp.stdio_bridge`, not `src.mcp.server`; rerun the installer if needed. Restart DeepSeek Harness after installing |
| Recall misses a known memory, or the agent reports a missing, unregistered, or ambiguous workspace | Check Library, active project, archive or supersession, conflicts, and the question; retry with the registered absolute project folder (or opt into `applicability="meaning"` for cross-project Recall). DSH preview auto-recall and Remember handle an unregistered workspace without manual setup. A text-search match does not guarantee Recall eligibility |
| Snapshot is old after Reload | Reload rereads the same file; ask your agent to open Home again. Do not delete storage or remove locks |
| Usage cost or task result is unavailable | Check **Usage details**; do not substitute an estimate for a measured result |

For persistent failures, use **Recover → Support report**. Do not reset your
memories, edit database files, or remove locks as a first response.

## Dashboard reference

The [website guide](https://elefante.ai/docs#dashboard) explains the dashboard in
a browser. The [offline HTML reference](how-to/view-dashboard.html) covers every
control, score, and receipt; **GitHub displays HTML source**, so choose
**Download raw file** and open it locally. It loads no external scripts.

<a id="advanced-reference"></a>

## Reference — advanced and operator

| Guide | Use it for |
|---|---|
| [Install Elefante](how-to/install.md) · [Configure a host](how-to/configure-ide.md) · [Agent handoff](how-to/agent-handoff.md) | Setup, adapters, manual or community connection |
| [Run the MCP runtime](how-to/run-mcp-server.md) · [Restart](how-to/restart.md) | Source startup, full-surface proof, service restart |
| [Backup and rollback](how-to/rollback.md) · [Docker and Agent Zero](how-to/docker.md) · [Kuzu](how-to/kuzu-troubleshooting.md) | Manual recovery, container setup, graph locks |
| [Tools and prompts](reference/tools.md) · [Memory schema](reference/memory-schema.md) | Parameters, results, safety rules, provenance, lifecycle |
| [Scoring](reference/scoring.md) · [Ingestion](reference/ingestion.md) · [Dashboard snapshot](reference/dashboard-snapshot.md) · [Token Intelligence](reference/token-intelligence.md) | Retrieval details, snapshot controls, usage evidence |
| [Architecture](reference/architecture.md) · [Vision](explanation/vision.md) · [Agent examples](../examples/AGENT_TUTORIAL.md) | System design, product purpose, host instructions |

This guide describes released v2.18.1 behavior, not planned features or a
promise of better answers on every task. For contributing to Elefante, start
with [CONTRIBUTING](../CONTRIBUTING.md).
