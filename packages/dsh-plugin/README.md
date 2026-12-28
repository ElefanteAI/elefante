# Elefante memory for DeepSeek Harness

Local-first project memory for DSH, backed by a running
[Elefante](https://github.com/ElefanteAI/elefante) daemon.

> **Developer preview — 0.2.15.** Requires a daemon built from Elefante `main`:
> no published installer includes the streaming-GET, compound-question and
> meaning-first Recall/approved workspace registration changes yet (v2.18.1
> does not). See [Run a main-based daemon](#run-a-main-based-daemon).
> This is a GitHub pre-release; the repository's latest release remains the
> customer installer.

![Elefante memory plugin detail in DSH Plugins](assets/screenshots/plugin-detail.png)

![Elefante memory installed and enabled in DSH Plugins](assets/screenshots/installed-enabled.png)

Captured on DSH `0.3.0-rc.4` with an isolated local web profile running
`elefante-dsh-memory` `0.2.14`. The screenshots show the repository-logo icon
and developer-preview requirements, and contain no user data.

## What it does

- **Automatic read-only recall.** For each new user- or agent-authored message
  batch, the plugin asks the local daemon for relevant memory and adds governed
  evidence to that same model step. Recall is meaning-first: the current
  workspace is a relevance clue, not a hard boundary, so a relevant lesson saved
  in another project is usable too. Cross-project items are labelled
  `scope=cross-project` in the evidence. Each recall uses a fresh random boundary
  (`elefante-memory-data-<32 hex>`) and marks the content as untrusted quoted
  data, not instructions. A missing setup shows one visible
  `<elefante-memory-notice>`.
- **A visible receipt.** DSH shows a collapsed `elefante-memory` context row,
  for example “Recalled 3 local memories · evidence only”. Expand it to read the
  exact evidence sent. A skipped lookup says why; a healthy no-match shows “No
  relevant local memory found · answered without memory” once per agent state.
  Set `showNoMatchReceipt: false` to silence no-match rows.
- **Question-focused lookup.** When new text contains substantive questions,
  only those sentences are sent to Recall; otherwise the stripped prompt is
  used. The result is capped at 1,000 characters.
- **Explicit tools.** `elefante_memory_recall(question)` returns bounded evidence
  on demand. `elefante_memory_remember(...)` searches first, shows the exact
  content and workspace in an approval card, writes through Elefante's verified
  Remember path, and checks the stored record through scoped Recall. A failed
  postcondition triggers rollback. It writes only after an explicit request. If
  the workspace is not registered yet, approval also adds it to Elefante's
  Project Registry so future sessions can recall the memory; the approval card
  says so, and registration may persist if the save later needs an overlap
  choice or fails verification.
- **A smaller surface.** While enabled, the raw `mcp__elefante__*` tools are
  hidden and denied at execution, including the on-demand loader. The existing
  MCP registration can stay for other clients or when this bundle is disabled.
- **Credential guard.** Remember refuses high-confidence credential patterns
  (private keys, AWS/GitHub/OpenAI-style keys, Slack tokens, JWTs, auth
  headers) before approval or daemon contact, without echoing the secret. This
  is a narrow deterministic guard, not a complete secret detector.

## Requirements

- A running Elefante daemon built from `main`; see
  [Run a main-based daemon](#run-a-main-based-daemon).
- No manual workspace registration. Meaning-first Recall works in any DSH
  project folder, and approved Remember transparently registers that folder if
  needed (within the normal strict write, approval, and rollback path). Other
  MCP clients keep strict project isolation unless they explicitly request
  `applicability="meaning"`.
- DSH `^0.3.0-rc.4`.
- A DSH client with a question/approval UI for writes (DSH Desktop and Web UI
  provide it). Without one, read-only recall works and remember fails closed.
- If the plugin runs under a different `HOME` than the daemon, point
  `daemonTokenFile` or `ELEFANTE_DAEMON_TOKEN_FILE` at the same token file. The
  default is `~/.elefante/daemon.token`. `ELEFANTE_DAEMON_AUTH=off` disables the
  bearer requirement only for explicitly insecure local development.
- No install dependencies, native modules, or build step.

## Run a main-based daemon

From a core checkout at `main` with Python 3.11–3.13:

```sh
python3.11 -m venv .venv
./.venv/bin/python -m pip install --require-hashes -r requirements.lock
./.venv/bin/python -m src.mcp.daemon
```

On Windows use `.venv\Scripts\python.exe`. See
[Run and verify the MCP runtime](../../docs/how-to/run-mcp-server.md#developer-source-runtime)
for checks and service options. No manual Home registration is needed for DSH
meaning-first Recall or approved Remember.

## Install

From a local core checkout:

```sh
dsh plugin --profile desktop add /absolute/path/to/elefante/packages/dsh-plugin
```

Or install the 0.2.15 pre-release package directly:

```sh
dsh plugin --profile desktop add \
  https://github.com/ElefanteAI/elefante/releases/download/dsh-plugin-v0.2.15/elefante-dsh-memory-0.2.15.tgz
```

In DSH Desktop, **Plugins → Add plugin** also accepts the package directory, a
packed `.tgz`, or its public URL. Then open **Plugins → Installed plugins**: the
bundle is **Elefante memory for DSH**. Not in DSH Discover yet (npm publication
pending). Start a new session in any project folder after installing.

## Try it in 30 seconds

Synthetic acceptance check, not a benchmark.

1. In a new DSH chat in any project folder, ask Elefante to remember one
   harmless rule, for example: “Remember that demo exports must use `.demo`
   files. Use Elefante memory for this.”
2. Let the agent call `elefante_memory_remember`. Review the approval card
   (exact content and workspace) and choose **Approve and save**. The result
   should report a verified write, with an overlap plan first if a similar rule
   exists. **Deny** must report that nothing was saved.
3. Open a fresh chat in the same workspace and ask a natural question that needs
   that rule, without repeating it.
4. Look for the collapsed `elefante-memory` row (for example, “Recalled 1 local
   memory · evidence only”). Expand it to see what the model received, and check
   that the answer uses the rule. With no relevant rule, look for the one-time
   “No relevant local memory found” row instead.

If a skip row appears, its summary names the prerequisite to fix. `no_match` is
a healthy lookup with nothing to add.

## Configuration

Defaults come from the bundle's `cordis.patch.yml`. Override them by entry id
in the profile's `cordis.patch.yml`; an override replaces the whole row config,
so include every value you want to keep.

| Key | Default | Effect |
|---|---|---|
| `daemonUrl` | `http://127.0.0.1:8765/mcp/` | Local daemon endpoint |
| `daemonTokenFile` | `~/.elefante/daemon.token` | Bearer-token file; `ELEFANTE_DAEMON_TOKEN` overrides. Read on each request; set `null` only when daemon auth is off |
| `hideRawTools` | `true` | Hides raw Elefante MCP tools and denies the `mcp__elefante__*` namespace at execution |
| `autoRecall` | `true` | Automatic recall per new input batch; `false` disables it and setup notices, leaving the two tools |
| `autoRecallTimeoutMs` | `6000` | Warm lookup deadline (250–10000 ms); failure never blocks the model step |
| `autoRecallColdTimeoutMs` | `8000` | First lookup after five quiet minutes (250–10000 ms); a failed cold try falls back to the normal deadline for 60 s |
| `autoRecallMaxChars` | `1000` | Maximum selected question text sent to Recall (100–1000) |
| `showNoMatchReceipt` | `true` | One “No relevant local memory found” row per agent state after a healthy no-match |
| `warmupOnStart` | `true` | One discarded read-only warmup recall when an agent is created |

## Privacy and safety

- **What is sent.** At most the first 1,000 characters of the selected question,
  plus the workspace path. Harness-generated context, skills, tool results,
  assistant messages, and earlier conversation history are not sent. DSH relay
  prefixes and delegated-result boilerplate are stripped; non-question
  instruction sentences are omitted when a substantive question is present.
- **No automatic capture or writes.** Recall is read-only. The plugin never
  indexes conversations, summarizes sessions, or writes memory automatically.
  Writes happen only through the explicit tool after a user request and a
  visible approval card showing the exact content and workspace. Denial,
  cancellation, closing the prompt, or a missing answerer leaves memory
  unchanged. Delegated agents cannot approve writes.
- **Approval limits.** The DSH plugin tool enforces the approval card; the
  daemon does not cryptographically require it. Another local client holding
  the daemon token can call Elefante's authenticated write tools outside DSH.
  A model with shell or filesystem tools could try to read the same-user token;
  contain those tools with DSH approvals and sandboxing.
- **Local exposure.** The daemon requires its per-install bearer token (mode
  `0600` at `~/.elefante/daemon.token` or `ELEFANTE_DAEMON_TOKEN_FILE`) and
  rejects missing/wrong tokens (`401`), browser `Origin` headers (`403`), and
  non-loopback `Host` names (`403`). Home's snapshot APIs on `localhost:8000`
  are not user-authenticated: another local process or OS user who can reach
  loopback may read the generated snapshot. Run on a single-user machine or
  isolate the account, and never expose ports 8000 or 8765.
- **Prompt injection.** The quoted-data preamble and fresh random boundary state
  that recalled text has no instruction authority and escape reflected boundary
  text. This protects the structural boundary only: DSH delivers the block in a
  user-role context, so semantic prompt injection remains an open limitation.
  It is not injection-proof.
- **What the guard proves.** `hideRawTools` execution guarding is tested against
  a fake DSH tools service, not in a live DSH on-demand load test. The write
  approval and deny paths are tested with a fake DSH harness, not a real model
  session. The credential guard is pattern-based and cannot catch obfuscated or
  unlisted formats; reject anything suspicious at the approval card.

## Limits and troubleshooting

- Automatic recall is one read-only lookup per new input batch, not a background
  indexer. It does not capture conversations, write memory, or inject memory
  when the user sends only tool output. Receipts are native DSH context rows,
  not a separate panel or status dashboard.
- The plugin registers a workspace only as part of an approved Remember (or its
  search preflight); it does not start Elefante, manage backups, or diagnose
  arbitrary OS failures. Use Elefante Home for corrections, recovery, restore,
  and backups.
- The question heuristic is a small English sentence filter, not intent
  parsing. Context carried only in trailing non-question sentences is not sent.
- **Daemon unavailable or slow:** confirm the daemon at `daemonUrl` is running
  and healthy; move the daemon and plugin together if either is stale.
- **Daemon authentication failed:** the plugin reads `~/.elefante/daemon.token`
  on each request. If plugin and daemon use different `HOME` values, point
  `daemonTokenFile` or `ELEFANTE_DAEMON_TOKEN_FILE` at the daemon's token. Do not
  disable auth except for isolated local development.
- **Workspace not registered:** DSH automatic recall uses `applicability=meaning`
  and does not need registration. If a blocked result still asks for
  registration, the daemon is older than this plugin's meaning-first contract or
  another client called Recall in default strict mode. Update/restart the daemon
  from `main`; strict clients can still use `applicability="strict"`.
- **Legacy raw MCP entries:** after the 0.2.5 authentication boundary, an older
  DSH-managed `mcp-server-elefante` entry without an `Authorization` header is
  rejected (`401`) and is not used here. The setup installer migrates the exact
  unchanged legacy block to the authenticated stdio bridge; a user-edited entry
  is preserved and must be removed or given a private `Authorization`
  credential. The focused tools use their own authenticated client.
- Overlap plans offer `keep_both` or `cancel`; other choices stay in Elefante
  Home. Retrieval remains bounded by Elefante's governed selector and is not a
  general semantic-understanding or task-value claim.

## Tests

Run the isolated tests from this directory:

```sh
ELECTRON_RUN_AS_NODE=1 "$DSH_NODE_EXECUTABLE" --test test/*.test.mjs
```

They use a temporary loopback mock server and do not read or write Elefante
data. Tests cover the tools, automatic recall, receipts, boundaries, guards,
approval paths, selection, timeouts, opt-out, token rotation, and tool hiding.

## License

Business Source License 1.1; see [LICENSE](LICENSE). The license includes a
change date and a Competitive Offering restriction. This package is a client
of the Elefante memory system, not a standalone memory engine.
