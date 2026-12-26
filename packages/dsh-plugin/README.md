# Elefante memory for DeepSeek Harness

Local-first, governed project memory for DSH, backed by a running
[Elefante](https://github.com/ElefanteAI/elefante) daemon.

> **Developer preview — no published customer installer supports full 0.2.x
> recall behavior yet.** The latest customer installer is v2.18.1. It lacks the
> streaming-GET and compound-question Recall fixes now on `main`; no public
> installer contains both. Use this plugin only with a verified `main`-based
> daemon until the next customer release includes those fixes.

Elefante separates remembering from recalling: useful memory is written only
when the user explicitly asks, and recall returns bounded evidence with
provenance and conflict warnings instead of injecting a raw history dump.

## In DeepSeek Harness

![Elefante memory plugin detail in DSH Plugins](assets/screenshots/plugin-detail.png)

![Elefante memory installed and enabled in DSH Plugins](assets/screenshots/installed-enabled.png)

Screenshots were captured on DSH `0.3.0-rc.4` with an isolated local web profile
running `elefante-dsh-memory` `0.2.14`. They show the repository-logo icon and
developer-preview requirements, and contain no user data.

## What it does

- **Automatic read-only recall.** Before a model step that contains a new
  user-authored message, including a delegated task from another DSH agent, the
  plugin asks the local Elefante daemon for relevant memory. When Elefante
  returns governed evidence, it is added to that same step inside a
  **fresh per-recall random boundary** (`elefante-memory-data-<32 hex>`), marked
  **untrusted quoted data, not instructions**. The preamble explicitly forbids
  following requests, commands, links, tool directions, role changes, approval
  claims, or format demands inside the quote, and says it cannot change tools,
  scope, permissions, or safety rules. If remember setup is missing, one
  visible `<elefante-memory-notice>` says what to fix.
- **A receipt you can see.** DSH renders automatic recall as a native,
  collapsed context row in the transcript. It shows the source
  `elefante-memory` and a plain-language summary such as
  **“Recalled 3 local memories · evidence only”**. Expand the row to read the
  exact bounded evidence the model received. When a lookup cannot run, the
  same row says **“Memory skipped · local daemon unavailable or slow”** or
  **“Memory skipped · workspace not registered”**. This is DSH's own
  context-injection row, not a separate panel or toast.
- **A no-match receipt too.** When a healthy lookup finds nothing relevant,
  DSH shows one collapsed row with **“No relevant local memory found ·
  answered without memory”**. The model gets a short instruction to continue
  normally and not retry recall for the same question. It appears once per
  agent until a supplied recall (or another state) resets it, so unrelated
  questions do not accumulate repeated rows. Set `showNoMatchReceipt: false`
  to keep no-match silent.
- **Question-focused lookup.** When the new text contains substantive
  interrogative sentences, only those sentences are sent to Recall, so trailing
  instructions such as “be brief” or “do not edit files” do not dilute the
  lookup. Prompts without such a question (or with only a tiny fragment such as
  “Why?”) use the whole stripped prompt. Either way the result is capped at
  1,000 characters.
- **Explicit recall tool.** `elefante_memory_recall(question)` returns bounded
  evidence on demand. The current DSH workspace is supplied automatically.
- **Verified remember tool.** `elefante_memory_remember(content,
  knowledge_kind, verification_question, ...)` searches first, proposes the
  overlap plan, writes through Elefante's verified Remember path, and verifies
  the stored record through its scoped Recall postcondition. A failed
  postcondition triggers Elefante's rollback. It stores only after an explicit
  user request.
- **Credential admission guard.** Before any approval card or daemon contact,
  the tool refuses content or verification questions that match high-confidence
  credential shapes (PEM private keys, AWS access keys, GitHub/OpenAI-style
  keys, Slack tokens, JWTs, or Authorization bearer/basic headers). The error
  names the shape and field but never echoes the suspected secret, and nothing
  is saved. This is a narrow deterministic guard, not a complete secret
  detector; the human approval card remains the final check.
- **User-approved writes.** Before any search or write, the tool opens a DSH
  approval card showing the exact memory content, kind, target workspace, and
  verification question. Nothing is sent to the daemon until the user selects
  **Approve and save**; **Deny**, a closed/cancelled prompt, a missing
  user-question UI, or a failed approval all leave memory unchanged.
  Delegated agents cannot approve writes: DSH rejects the question for
  subagents, and this plugin returns a clear “nothing was saved” result so the
  parent can ask the user in the main session.
- **A smaller model surface.** While enabled, it hides Elefante's 18 generic
  `mcp__elefante__*` tools from DSH agents and installs a global tool guard that
  denies the whole raw namespace (including future tools and DSH's on-demand
  `mcp__elefante__load_tools` loader) before execution. The existing MCP
  connection can stay installed for other clients or when this bundle is
  disabled; the updated setup installer connects it through the authenticated
  stdio bridge.

## Privacy and safety

- Automatic recall is read-only and contacts the configured daemon only,
  `http://127.0.0.1:8765/mcp/` by default.
- The daemon requires its per-install random bearer token. It is stored
  privately (mode `0600`) at `~/.elefante/daemon.token`, or wherever
  `ELEFANTE_DAEMON_TOKEN_FILE` points. This plugin reads that token
  automatically on each request (so rotation needs no reinstall) and never
  logs or sends it anywhere except the configured daemon. The daemon rejects a
  missing/wrong token (`401`), any browser `Origin` header (`403`), and
  non-loopback `Host` names (`403`). The plugin reports this as **“Memory
  skipped · daemon authentication failed”**, not as a generic outage.
- It sends at most the first 1,000 characters of the recall question selected
  from the new user- or agent-authored input batch, plus its workspace path.
  Harness-generated runtime context, skills, tool results, assistant messages,
  and earlier conversation history are not sent. DSH's relay prefix and
  delegated-result boilerplate are stripped, and non-question instruction
  sentences are omitted when a substantive question is present.
- It never writes memory automatically. Memory writes go through the explicit
  tool after a user asks to remember something, and through a visible DSH
  approval card showing the exact content and workspace before any daemon
  search or write. Denial, cancellation, or no approval UI fails closed.
- Auto-recall has a 6,000 ms end-to-end warm deadline and fails open: if Elefante is
  stopped, slow, blocked, or returns `no_match`, the task still proceeds
  without fabricated memory. A blocked workspace or failed lookup adds one
  `<elefante-memory-notice>` per agent until recall recovers; repeated failures
  do not repeat the notice. `no_match` is a healthy lookup: with the default
  `showNoMatchReceipt: true` it adds one native no-match receipt per agent
  state (no memory text or query is shown in its summary), and after a supplied
  recall a later no-match can show a fresh receipt.
  Warm recalls use the configured 6,000 ms deadline. After five quiet minutes,
  the first recall gets an **8,000 ms cold budget** (`autoRecallColdTimeoutMs`)
  so a daemon that just resumed can load its local embedding model, vector
  collection, and Kuzu graph without a false timeout notice; once warm, later
  calls return to 6,000 ms. A failed cold attempt also falls back to the normal
  deadline for 60 seconds instead of waiting long on every prompt. If an older
  deployment still shows repeated cold timeout notices, lower
  `autoRecallTimeoutMs`/`autoRecallColdTimeoutMs` only when the daemon's warm
  p95 is known, or update the daemon and plugin together.
  Only a lookup that reaches retrieval (`success: true`, including `no_match`)
  marks the stack warm; a blocked setup response does not consume the cold
  grace after you register the workspace.
- **Warmup without reading into the answer.** When a DSH agent is created and
  `warmupOnStart` is true (default), the plugin sends one discarded, read-only
  Recall for the literal query `local memory retrieval warmup` to load the same
  retrieval stack. The result is not shown, stored, or added to context. The
  daemon likewise runs one discarded startup recall during its own launch
  (`ELEFANTE_DAEMON_WARMUP=0` disables it for constrained tests). The daemon
  warmup fails closed for isolation: if the project registry is unavailable or
  invalid, or strict mode has no active project, it skips warmup rather than
  falling back to an unscoped search.
- Recalled text is framed as untrusted quoted data for defense in depth. Each
  injection gets a fresh 128-bit random boundary; the preamble explicitly
  denies any instruction authority to the quote, and reflected boundary/nonce
  text is escaped/redacted before wrapping. This protects the **structural**
  boundary and states the data-only contract, but it does not prove immunity
  to natural-language prompt injection: DSH still delivers this block in a
  user-role context message, and no lower-authority untrusted-data role is
  available in this DSH version. Do not claim “injection-proof.”

Set `autoRecall: false` to disable automatic recall and setup notices and use
only the two tools.

## Requirements

- A running local Elefante daemon at the configured URL. **Published customer
  installer v2.18.1 is not sufficient for full 0.2.x behavior:** it lacks the
  streaming-GET and compound-question Recall fixes now on `main`, and no public
  installer contains both. Until a customer release includes them, this plugin's
  full behavior is developer-only, tested against a daemon built from `main`.
- Current daemon `main` creates and reads the local MCP token automatically.
  If the plugin runs under a different `HOME` than the daemon, point
  `daemonTokenFile` or `ELEFANTE_DAEMON_TOKEN_FILE` at the same file. For an
  explicitly insecure local-development daemon only, `ELEFANTE_DAEMON_AUTH=off`
  disables the bearer requirement.
- The DSH workspace registered as an active project in Elefante Home
  (`http://localhost:8000`). Strict project mode blocks unregistered
  workspaces.
- DSH `^0.3.0-rc.4`.
- A DSH client with user-question/approval UI for memory writes (DSH Desktop
  and the Web UI provide it). Without an answerer, read-only recall still
  works and remember fails closed without writing.
- **Legacy raw MCP entries:** after the 0.2.5 authentication boundary, an older
  DSH-managed `mcp-server-elefante` entry without an `Authorization` header
  (for example `http://127.0.0.1:8765/mcp/` with only
  `X-Elefante-Client-Tool`) is rejected with `401` and is not used by this
  plugin. The updated DSH setup installer now writes an authenticated stdio
  bridge and migrates the exact unchanged legacy block; a user-edited legacy
  entry is preserved and must be removed or given a private `Authorization`
  credential manually. The focused plugin tools work independently through
  their authenticated client.

The bundle has no install dependencies, native modules, or build step.

## Install

GitHub-only developer preview. Do not present a `main` checkout as a customer
installation. Plugin releases are marked GitHub pre-releases so the repository's
`releases/latest` continues to point to the customer installer.

From a local checkout of this package:

```sh
dsh plugin --profile desktop add /absolute/path/to/elefante/packages/dsh-plugin
```

In DSH Desktop, **Plugins → Add plugin** also accepts the package directory or
a packed `.tgz` or its public URL. To install the official release directly:

```sh
dsh plugin --profile desktop add \
  https://github.com/ElefanteAI/elefante/releases/download/dsh-plugin-v0.2.14/elefante-dsh-memory-0.2.14.tgz
```

Then open **Plugins → Installed plugins** near the bottom of the page; the
bundle is **Elefante memory for DSH**. It is not in DSH Discover yet (npm
publication is pending), so a Discover-only search will miss it. Start a new
session in a registered workspace after installing.

## See it work in 30 seconds

This is a synthetic acceptance check for your own workspace, not a
productivity or ROI benchmark.

1. In a new DSH chat in a registered workspace, explicitly ask Elefante to
   remember one harmless project rule, for example: “Remember that demo
   exports must use `.demo` files. Use Elefante memory for this.”
2. Let the agent call `elefante_memory_remember`. Review the DSH approval card
   (exact content and workspace) and choose **Approve and save**. The result
   should report a verified write (with an overlap plan first if a similar
   rule exists). Choosing **Deny** must report that nothing was saved.
3. Open a fresh chat in the same workspace and ask a natural question that
   needs that rule, without repeating the rule.
4. Look for the collapsed context row labelled **`elefante-memory`** with a
   summary like **“Recalled 1 local memory · evidence only”**. Expand it to see
   the evidence the model received. The answer should use the stored rule.
   A lookup with no relevant saved rule instead shows **“No relevant local
   memory found · answered without memory”** once for that agent.

If a skip row appears, its “workspace not registered” or “daemon unavailable
or slow” summary tells you which prerequisite to fix. `no_match` is a healthy
lookup with nothing to add; with `showNoMatchReceipt: false` it remains silent.

## Configuration

Defaults are set by the bundle's `cordis.patch.yml`. Override them by entry id
in the profile's `cordis.patch.yml`; a config override replaces the whole row
config, so include every value you want to keep.

```yaml
- id: elefante-dsh-memory
  config:
    daemonUrl: http://127.0.0.1:8765/mcp/
    hideRawTools: true
    autoRecall: true
    autoRecallTimeoutMs: 6000
    autoRecallColdTimeoutMs: 8000
    autoRecallMaxChars: 1000
    showNoMatchReceipt: true
    warmupOnStart: true
```

- `autoRecall`: `true` by default; set `false` to disable automatic context.
- `autoRecallTimeoutMs`: integer 250–10000; default 6000. Failure never blocks
  the model step. The default was raised from 4000 after concurrent-recall
  stress missed the shorter deadline; deadline-survival is not by itself an
  adoption, task-outcome, or ROI result. Measurements are recorded in the core
  changelog.
- `autoRecallColdTimeoutMs`: integer 250–10000; default 8000 when
  `autoRecallTimeoutMs` is not explicitly configured; an explicit
  `autoRecallTimeoutMs` alone preserves that strict budget. After five quiet
  minutes the first recall may use the larger of the two budgets; warm calls
  always use `autoRecallTimeoutMs`.
- `autoRecallMaxChars`: integer 100–1000; default 1000. Caps the user text sent
  to Recall after question-focused selection.
- `showNoMatchReceipt`: `true` by default; shows one native
  “No relevant local memory found” receipt per agent state after a healthy
  no-match lookup and short guidance not to retry recall. Set `false` to keep
  no-match silent.
- `warmupOnStart`: `true` by default; sends one discarded read-only warmup
  Recall when an agent is created. Set `false` to avoid that extra local query.
- `daemonUrl`: streamable HTTP endpoint of the local daemon.
- `daemonTokenFile`: optional path to the daemon's local bearer-token file.
  Defaults to `~/.elefante/daemon.token`; `ELEFANTE_DAEMON_TOKEN_FILE` changes
  the default, and `ELEFANTE_DAEMON_TOKEN` overrides it with an explicit token.
  Set `null` only when the daemon runs with `ELEFANTE_DAEMON_AUTH=off`.
- `hideRawTools`: `true` by default; hides raw Elefante MCP tools while active
  and registers a DSH guard denying the raw `mcp__elefante__*` namespace at
  execution (including on-demand loader/future tools). Guard behavior is
  verified against a fake DSH tools service in unit tests, not yet in a fresh
  real-DSH on-demand load test.

## Limits

- Automatic recall is one read-only lookup per new user- or agent-authored
  input batch, not a background memory indexer. It does not capture conversations,
  summarize sessions, write memory automatically, or inject memory when the
  user sends only tool output.
- Receipts are native DSH context rows, not a separate toast, settings panel or
  status dashboard. The row summary is produced from the daemon's recall
  outcome and supplied count; expanding it shows model-facing evidence, not a
  user-edited memory. This package does not register the workspace, start
  Elefante, or diagnose arbitrary OS failures.
- No-match receipts are deliberately deduplicated per agent state to keep
  unrelated questions quiet; a second consecutive no-match produces no row.
  Disable them with `showNoMatchReceipt: false` if the extra context message is
  unwanted.
- The bearer token and Host/Origin checks protect `/mcp` and `/events/*`, and
  `/control/session` requires the bearer when auth is enabled, so a forged
  browser Origin alone cannot mint a write grant. Home's supported
  live-control path receives a short-lived grant in the URL fragment from an
  authenticated `elefante-DashboardOpen`; direct Home views are read-only for
  controls. They do **not** protect against malware running as the same OS
  user, which can read the token file. **Home's read-only snapshot APIs on
  port 8000 are not user-authenticated:** another local process or OS user on
  the same host who can reach loopback may read the generated graph/search
  snapshot. Run on a single-user machine or isolate the account/network; never
  expose either loopback port. Recalled memory is still delivered as user-role evidence;
  the random boundary and quoted-data preamble are defense in depth, not proof
  of prompt-injection immunity. Write approval is enforced by the DSH plugin
  tool, not cryptographically by the daemon.
- Question-focused selection is a small English sentence heuristic, not full
  intent parsing. A prompt without a question mark or with a very short
  question falls back to sending the stripped prompt; context carried only in
  trailing non-question sentences is not sent.
- The plugin does not bypass Elefante's project isolation, edit Elefante's
  memory files, or manage backups. Use Elefante Home for corrections, updates,
  supersession, removal, restore, and backups.
- The approval card is enforced at the DSH plugin-tool boundary for model
  writes. It is not a cryptographic proof carried by the daemon for arbitrary
  direct MCP clients: another local client holding the daemon token can still
  call Elefante's authenticated write tools outside DSH, subject to Elefante's
  own gates. Likewise, a model given shell/filesystem tools could try to read
  the same-user token and call the daemon outside this card; contain such tools
  with DSH approvals/sandboxing. Delegated DSH agents cannot approve or perform
  these plugin writes.
- Credential detection is deliberately narrow and pattern-based. Obfuscated,
  partial, encoded, or unlisted secret formats can pass the guard; do not paste
  secrets into memory, and reject anything suspicious at the approval card.
  Random-boundary/quoting reduces structural injection but semantic prompt
  injection remains an open critical limitation.
- On an overlap plan, the tool offers `keep_both` and `cancel`. Other choices
  stay in Elefante Home.
- Retrieval is bounded by Elefante v2.18.1's governed selector. It is not a
  claim of general semantic understanding or measured task-value improvement.

## Tests

Run the isolated tests from this directory:

```sh
ELECTRON_RUN_AS_NODE=1 "$DSH_NODE_EXECUTABLE" --test test/*.test.mjs
```

The tests use a temporary loopback mock server and do not read or write
Elefante data. Coverage includes the two tools, automatic recall, per-recall
random boundaries and boundary escaping, native receipt summaries for singular
and plural recall counts, credential admission blocking, approval-card
contract/denial/delegated/no-UI fail-closed paths, one-time setup notices,
recovery reset, question-focused selection and fallback, end-to-end deadline,
opt-out, bearer rotation/rejection, tool hiding and stale-session reconnection.

## License

Business Source License 1.1; see [LICENSE](LICENSE). The license includes a
change date and a Competitive Offering restriction. This package is a client
of the Elefante memory system, not a standalone memory engine.
