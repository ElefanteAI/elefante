# Elefante Architecture

> **Release:** v2.18.1 · **Status:** released product contract

Elefante is a local persistent-memory service for AI agents. It stores semantic
memory and explicit relationships, exposes them through MCP, and keeps the
released customer runtime separate from the developer repository.

## Runtime topology

```text
MCP-capable host
  -> native loopback HTTP or storage-free stdio bridge
  -> one user-level daemon at 127.0.0.1:8765
  -> private Project Registry (strict project-isolation boundary)
  -> MemoryOrchestrator
       -> SQLite vector store (default)
       -> Kuzu graph store
       -> local directive store
```

- The customer installer places one stable account-level runtime. No agent host
  is required: the customer connects the detected hosts they choose, and
  readiness needs one verified connection. Every connected host is a
  compatible or preview adapter, never vendor-certified.
- The daemon is loopback-only and the transport is authenticated even on
  loopback. `src/mcp/daemon_auth.py` creates/loads one random bearer token at
  `~/.elefante/daemon.token` (mode `0600`, `ELEFANTE_DAEMON_TOKEN_FILE`
  override; the token is never logged). `/mcp` and `/events/*` require
  `Authorization: Bearer <token>`, reject any browser `Origin` header and
  non-loopback `Host` names. `/health` stays open for liveness probes;
  `/control/session` also requires that bearer when auth is enabled, because
  Origin alone is forgeable by any local process. Home's supported live-control
  path receives one short-lived grant in the URL fragment from an authenticated
  `elefante-DashboardOpen`; direct Home views cannot mint control sessions.
  Other `/control/*` routes require the resulting short-lived grant. Remote binding is rejected
  by default; `ELEFANTE_DAEMON_AUTH=off` is only an explicit local-development
  opt-out.
- The stdio bridge forwards MCP JSON-RPC and does not open databases.
- The stdio bridge reads the same private token file automatically and injects
  the bearer header; it never writes the token to logs, stdout, or errors.
- A long-lived bridge survives daemon
  replacement: only an HTTP 404 for its prior MCP session triggers one fresh
  initialization, one initialized-notification replay, and one retry of the
  interrupted request. Other errors are returned unchanged.
- Direct `python -m src.mcp.server` remains a source/developer compatibility
  path, not the customer-global topology.
- Legacy ChromaDB stores are supported only when explicitly configured; normal
  fresh installations use SQLite.

The runtime resolves the host working directory through one private versioned
Project Registry before a strict-mode Remember, Search, or Recall opens the
stores. The unique deepest active registered root wins. A
separate mode-0600 intent marker makes a missing, corrupt, conflicting, or
downgraded registry fail closed instead of reverting to global compatibility.
Strict mode remains the default Recall boundary. Explicit `applicability=meaning`
(used by the DSH developer-preview plugin) judges memory by meaning and task,
uses project/workspace as ranking clues, and does not require a registered
workspace for read-only Recall. Writes, corrections, and verification recalls
remain strict.

## Storage responsibilities

### SQLite vectors

The default vector store persists the complete versioned Memory JSON plus an
explicit float32 embedding. Search uses deterministic exact cosine similarity
and can combine semantic similarity with temporal vitality.

### Kuzu graph

Kuzu stores memory/entity/session structure and explicit relationships.
Write operations are transaction-scoped. Query results are materialized while
the owning connection is valid, and normal tool cleanup releases graph
resources after the operation.

### Directives

Directives are stored in a dedicated local JSON store. They are not semantic
memories and do not compete in similarity ranking. Active directives are
attached to normal product-operation and error responses; management paths do
not recursively inject them.

### Project Registry

The registry stores stable opaque project IDs, customer-visible names, canonical
roots, and active state. New strict-mode memories carry the resolved project ID,
root, and exact project scope. Search and strict-mode Recall force that same
pair after retrieval so graph, semantic, triggered, or merged candidates cannot
cross the project boundary. Meaning-mode Recall is an explicit read-only
opt-in: it searches all local projects, orders current-project evidence first,
omits redundant other-project claims when local evidence already covers them,
and tags delivered cross-project evidence `scope=cross-project`; opt-in
`always`/`triggered` policies and custom task scopes remain gated. An approved
DSH Remember may auto-register its workspace under the normal write lock before
the verified strict write. Removing a registration does not delete project
files or memory records.

## Write path

1. A host calls `elefante-Memory` with `action="add"`.
2. The Compliance Gate requires a prior memory search.
3. The orchestrator validates and deduplicates the candidate.
4. The configured embedding service creates a 768-dimensional
   `thenlper/gte-base` vector.
5. The complete memory record is written to the configured vector store.
6. Kuzu receives the corresponding memory node, entity relationships, and
   Source provenance when applicable.

Writes use transaction-scoped ownership. `elefante-System(action="enable")`
sets the logical mode and preloads the runtime; it is not a session-wide
exclusive database-lock contract.

## Correction path

`elefante-Memory(action="correct")` is the customer repair boundary. Edit,
Replace, Archive, and Restore share a verified-operation contract; Resolve keeps
its explicit two-record conflict-authority semantics while entering through the
same customer action.

1. Inspect one exact project-scoped target and bind record, graph, content, and
   scope hashes without writing.
2. Require user-directed authority, a bounded reason, a disposable likely
   future Recall question, protected-record confirmation when applicable, the
   normal compliance receipt, and the exact inspected hashes.
3. Perform the semantic mutation once under the transaction-scoped write lock.
4. Read back SQLite and Kuzu authority, atomically publish the private Home
   snapshot, and verify scoped Recall inclusion/exclusion.
5. If any postcondition fails, restore the exact memory, graph, snapshot, and
   operation-created provenance preimage. Incomplete compensation is `UNSAFE`.

Edit preserves the memory ID; Replace creates a new current assertion and keeps
the older one inspectable; Archive creates a service-owned restore point; and
Restore accepts only an unambiguous manual archive. Edit and Replace atomically
re-mine only deterministic `HAS_CONCEPT` links from corrected content, while
preserving explicit and structural graph relationships. Any failed re-mine or
later verification restores the previous relationship projection.

Advanced permanent deletion uses the same exact plan boundary plus a separate
final confirmation. While the outer write lock is held, Recover creates and
revalidates one fresh workflow backup. Correct removes the target from SQLite,
Kuzu, Home, scoped Recall, and unshared attachment storage. A failed
postcondition restores the backup; verified success destroys that temporary
backup and is explicitly non-recoverable.

## Retrieval path

1. The vector store finds semantic candidates.
2. Temporal vitality can influence the initial SQLite order.
3. The cognitive retriever combines vector, concept, co-activation, authority,
   and temporal signals.
4. Deprecated and archived memories are removed from normal results.
5. The result is returned with a compliance stamp and compact payload.

The released search path also supports bounded literal-trigger delivery. When a
caller supplies `surface_context` (or the query
itself is used as context), one read-only scan considers only memories with
`injection_policy=triggered`, requires a case-insensitive literal match, and
adds at most three results. Scope, lifecycle, source-trust, conflict, and
privacy gates still apply; the pass does not update access history or graph
state. If a workspace filter is supplied, it also uses the shared current-source
digest check on a deep copy and skips stale records. Typed, bounded file,
terminal-error, and conversation event adapters can supply this explicit
context through the loopback `/events/surface` endpoint. The event is scrubbed
and not persisted; the selector remains read-only and is not a second semantic
retriever.

The governed answer-context compiler also reports a bounded warning when a
candidate with a stored conflict relationship or contradictory status is
withheld. It never selects either side automatically, and the warning omits
internal memory IDs; the customer Recall text carries the same warning without
expanding its minimal payload.

The scoring details and known exposure-versus-utility limitation are in
[`scoring.md`](scoring.md). Retrieval ranks likely relevance; it does not prove
that a memory improved the downstream task.

## Response behavior

- Every normal non-Recall tool response includes heuristic `TOKEN_STATS`.
- `elefante-Recall` intentionally returns a minimal customer payload and keeps
  its token accounting internal. Its shared selector admits at most 12
  candidates in strict mode or 24 in meaning mode, delivers at most three
  memories within a 500 heuristic context-token budget; the complete
  pretty Unicode response is capped at 1,000 heuristic tokens and fails closed
  instead of truncating evidence. Success, abstention, invalid input,
  operator-disabled, and retrieval-failure paths keep the same seven fields.
- Normal memory, graph, context, session, ETL, and task operations also receive
  entrypoint/pitfall blocks and active directives.
- GraphConnect and ETL enrichment scrub complete nested payloads before
  persistence or delivery. Their mutating portions remain inside the
  transaction-scoped write lock; optional read-only status rendering happens
  after graph writes release that ownership.
- The default customer profile does not inject automatic tool-response context.
  Recall and the context prompt provide explicit bounded answer delivery.
- System, dashboard, and directive-management tools use a minimal management
  response.

See [`token-intelligence.md`](token-intelligence.md) and
[`tools.md`](tools.md).

## Trust and recovery boundaries

- Dashboard inspection APIs read a redacted snapshot rather than opening live
  stores, and browser Reload cannot regenerate it. **They are loopback-only
  but not user-authenticated:** another local process or OS user who can reach
  port 8000 may read the snapshot. Use a single-user account/network and never
  expose the port; this is a documented boundary, not a multi-user guarantee.
- Local Home controls expose only named Verified Correct, Verified
  Resolve, and Project Registry operations through a short-lived origin-bound
  capability. Correction plan tickets contain only target/action/hashes and are
  one-use; proposed content stays in the dialog and is resent only for apply.
  Home does not expose a generic MCP, database, path, query, or shell proxy.
  Registry, strict-intent, and Home-projection updates share an exact rollback
  boundary.
- Backup/restore is checksummed, dry-run-first, and preserves replaced data.
- JSON export is a portable, additive vector-memory migration source: the
  importer regenerates embeddings with the configured local model, preserves
  memory IDs/metadata, rejects collisions, and does not restore graph topology.
  CSV remains analysis-only. Neither human-readable format replaces a full
  binary backup.
- Host configuration is ownership-tracked; user-managed or modified entries
  are preserved.
- Migration of an existing legacy store is explicit, stopped-runtime,
  backup-gated support work.

## Optional local surfaces

- **Conflict repair:** a deterministic detector classifies only explicit
  same-proposition polarity or value contradictions. Ambiguous language
  abstains. `elefante-Memory(action="resolve")` is dry-run-first, keeps both
  records recoverable, and requires a user-selected winner when authority does
  not identify one. New customer repair flows use
  `elefante-Memory(action="correct", correction="resolve")`; the direct Resolve
  verb remains a compatibility path.
- **Host event ingress:** `/events/surface` requires the daemon bearer token,
  accepts bounded, privacy-scrubbed
  file, terminal-error, and conversation envelopes, runs the same read-only
  governed selector, and does not persist the event body. Hosts must opt in and
  send the event; Elefante does not silently intercept activity.
- **Session Distiller:** foreground `--watch` mode processes changed supported
  session files serially and stores nothing unless `--store` is supplied.
- **Concurrency-safe graph ownership:** the MCP server closes the shared Kuzu
  graph store only when the last in-flight tool invocation finishes. A single
  recall completing must never close the store while a peer recall is reading
  it; sequential calls still release the transaction-scoped lock after each
  call. Stress evidence: 100 concurrent shared-client recalls failed 82/100
  and restarted the daemon before the fix; three after-fix runs were 100/100
  each with a stable daemon PID.
- **Cold-start warmup:** on launch the daemon runs one discarded, read-only,
  project-scoped Recall after the MCP manager starts, loading the embedding
  model, vector collection, Kuzu store, and orchestrator before the user's
  first prompt (`ELEFANTE_DAEMON_WARMUP=0` disables it for tests). Measured
  after cold start: first authenticated Recall fell from **3,350.6 ms** to
  **173.5 ms** (warmup itself **605.4 ms**, next recall **126.1 ms**). The DSH
  plugin also sends one discarded local warmup query on `agent/created`,
  remembers a five-minute warm window, and grants a larger first-call cold
  budget after five quiet minutes while keeping the normal 6,000 ms deadline
  for warm calls. Startup warmup fails closed when the project registry is
  unavailable/invalid or strict isolation has no active project: it never
  falls back to an unscoped search. A blocked lookup does not mark the stack
  warm or consume cold grace. Warmup runs inside the same active-work graph
  fence as tool calls, so an overlapping short tool cannot close Kuzu under
  it, and it skips baseline specification writes; the first normal recall
  ensures that baseline. The plugin bounds initialize/stale-session reconnect
  handshakes with the same caller deadline and single-flights concurrent
  agent-created warmups.
- **Session Intelligence:** a separate consent-gated SQLite ledger accepts
  typed provider-actual or estimated usage metadata through its CLI or
  `/events/usage`. It supports dated rate cards, outcome records, Signal Cards,
  aggregate training hypotheses, retention, export, and deletion. Prompts,
  transcripts, responses, hidden reasoning, and credentials are invalid input.
  After permission, the released runtime uses a bounded asynchronous writer at
  the shared MCP boundary; it captures local estimates, not provider model
  usage. Home still reads a snapshot, with content-free process health supplied
  by its owning daemon. See
  [capture, evidence and control boundaries](token-intelligence.md#persistent-session-intelligence).
- **Team Sync:** signed, exact-scope local bundles export only an explicit
  memory-ID allowlist. Imports are additive, dry-run-first, conflict-withholding,
  and backup-gated for non-empty stores. Elefante provides no cloud transport.
- **Media attachments:** bounded local image, audio, and video files live in a
  private content-addressed store with integrity metadata and text descriptions.
  Elefante performs no OCR, transcription, model analysis, or network upload.

## Developer-only boundary

The default-off Task Intelligence tool, causal evaluation ledger, benchmark,
and automatic tool-response context pilot are developer surfaces. They have not
established representative multi-task outcome lift and are not part of the
18-tool customer profile. Automatic age-based forgetting, a background
Distiller service, cloud Team Sync transport, and vendor certification of host
adapters are also not shipped claims.

## Source authorities

- `src/core/orchestrator.py` — memory lifecycle and dual-store coordination
- `src/core/sqlite_vector_store.py` — released vector backend
- `src/core/graph_store.py` — Kuzu boundary
- `src/core/retrieval.py` — five-signal ranking
- `src/mcp/daemon.py` and `src/mcp/stdio_bridge.py` — customer topology
- `src/mcp/server.py` — MCP schemas, dispatch, and response contract
- `scripts/setup/` — installer and host integration behavior
