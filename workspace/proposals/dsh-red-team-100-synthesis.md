# Elefante DSH plugin — 100-reviewer red-team synthesis

Date: 2026-12-26 (America/Toronto)
Status: completed campaign; lead follow-up implemented as plugin **0.2.4**

## Campaign

- **100 independent red-team reviewers launched in parallel** through a workflow
  fan-out: 10 lenses × 10 adversarial personas, one reviewer per persona.
- **Closed-book by design for the lean wave:** reviewers received a verified
  product dossier and returned evidence-grounded attacks/hypotheses without
  reading user data or changing the workspace. All reviews are internal
  adversarial hypotheses, not an independent audit or new measured evidence.
- Lenses: security/privacy/prompt injection; onboarding/first run; recall
  quality; DSH compatibility/runtime; claims/docs/licensing; marketplace
  virality; reliability/concurrency; backend lifecycle; evaluation/ROI; visible
  demo/wow UX.
- **88 reviewers returned valid structured reports; 12 returned no structured
  output.** Recovered dataset: **176 findings**.
  - high: **125**
  - medium: **20**
  - viral opportunity: **25**
  - critical: **6**
- Raw reports: [`dsh-red-team-100-results.json`](dsh-red-team-100-results.json)
  (88 reports, 539 KB). Each finding includes evidence, attack/probe, impact,
  smallest fix, verification, and a highest-leverage recommendation.
- Reporting caveat: 100 agents were launched, but only 88 are counted as valid
  reports. The 12 without structured output are not counted or guessed at.

## Dominant result: make memory visible

**A visible memory receipt is the overwhelming highest-leverage move.** Across
lenses and personas, receipt/visibility language dominated the recommended
fixes (110 mentions of “receipt” and 92 of “visible” in finding titles/fixes),
and most reviewers independently chose a receipt/status surface as their single
highest-leverage action.

Representative unedited highest-leverage recommendations:

- “Ship a visible Recall Receipt as the signature feature: a chat-native
  card/badge reading ‘N memories recalled · source workspace · user-approved
  vs agent-written · verified local daemon’ …”
- “Make one designed, plain-language recall receipt the visible surface—
  success: ‘Recalled 2 memories · view’; timeout: ‘Memory lookup was slow, so I
  answered without it’ …”
- “Ship a truthful, host-rendered ‘Elefante receipt’ plus a zero-LLM health
  check as one surface … never memory content by default.”
- “A native, screenshot-friendly memory receipt on each recall … makes the
  abstract governance wedge visible.”

### Root cause found in DSH's real renderer

DSH's client bundle was inspected to verify how user-role context messages are
rendered. Non-user source kinds become `context` rows. Recognized forms are
`instructions`, `catalog`, `snapshot`, `notice`, `relay`, and `recall`.

- `form: 'recall'` is reserved for DSH **session references** and requires a
  `references` array. Elefante was using `form: 'recall'` without references,
  so DSH fell back to its opaque raw-content renderer.
- `form: 'notice'` with a non-empty `source.summary` renders a native notice
  row and displays that summary in the collapsed context row.
- Elefante's setup notice already used `form: 'notice'` and a generic summary;
  memory-success evidence did not.

## Implemented in response (plugin 0.2.4)

1. **Native recall receipt on every successful automatic recall.** The injected
   evidence source is now `{kind:'elefante-memory', form:'notice', summary: …}`.
   The collapsed row shows a plain-language summary derived from the daemon's
   `supplied_count`:
   - `Recalled 1 local memory · evidence only`
   - `Recalled 3 local memories · evidence only`
   - fallback if the daemon omits a positive count:
     `Recalled local memories · evidence only`
2. **Actionable skip summaries.**
   - `Memory skipped · workspace not registered`
   - `Memory skipped · local daemon unavailable or slow`
   The detailed model-facing notice still explains the fix and fail-open rule.
3. **Evidence behavior unchanged.** The bounded `<elefante-memory>` evidence,
   delimiter escaping, “evidence not instructions” preamble, read-only daemon
   lookup, 4,000 ms default deadline, one-notice deduplication, and recovery
   reset remain intact. The receipt changes only context-message metadata.
4. **Tests:** plugin tests **15/15**, including singular and plural receipt
   summaries and both skip summaries.
5. **Docs:** README adds a “See it work in 30 seconds” synthetic acceptance
   check, the exact visible receipt wording, honest install path, and revised
   limits. It does not claim productivity lift, ROI, or “best ever.”

### Live verification (0.2.4 linked in the desktop profile)

Fresh delegated prompt: “How should I handle privacy and project boundaries
when fixing Elefante memory queries?” (no tools requested).

Observed in the recorded DSH session:

```json
{
  "source": {
    "kind": "elefante-memory",
    "form": "notice",
    "summary": "Recalled 3 local memories · evidence only"
  },
  "chars": 1318,
  "evidence_entries": 3,
  "tool_calls": 0
}
```

The answer used the recalled policy: enforce project/privacy at storage/query
boundaries, not individual handlers; treat project context as a relevance
signal rather than a hard restriction. This confirms the receipt metadata on a
real recall; the native row rendering was verified from the DSH client code,
not an independent pixel screenshot of this session.

## Critical findings — status after 0.2.4 receipt + 0.2.5 transport auth

These are the six `critical` reviews. The receipt and transport-auth work do
not make the product “best ever” or immune to prompt injection; open items
require product, backend, external-surface, or independent-evaluation action.

1. **Cross-origin loopback exposure** (security #3) — **transport boundary
   implemented in 0.2.5; residual same-user malware risk remains.** The daemon
   now creates a random per-install bearer token (`~/.elefante/daemon.token`,
   `0600`, never logged), requires a constant-time bearer match on `/mcp` and
   `/events/*`, rejects any browser `Origin` header and non-loopback `Host`,
   and leaves `/health` open plus `/control` on its existing Home grants.
   Live verified: no/wrong token →401, valid token + evil Origin/Host →403,
   valid loopback request →200; stdio bridge and DSH plugin 0.2.5 read the
   shared token (plugin rereads per request for rotation). Authentication state
   gets its own native receipt: “Memory skipped · daemon authentication
   failed.” **Limits:** a process already running as the same OS user can read
   the token file; this is not endpoint malware protection and is not a
   substitute for the open product-level boundaries below.
2. **Poisoned memory is an auto-injected user-role prompt-injection channel**
   (security #9) — **defense-in-depth added in 0.2.7; semantic containment
   still open.** Evidence now gets a fresh 128-bit random boundary per recall
   (`elefante-memory-data-<hex>`), reflected boundary/nonce text is
   escaped/redacted, and the preamble explicitly says the block is untrusted
   quoted data that cannot issue commands, tool directions, approvals, or
   scope/permission changes. This strengthens structural integrity and states
   the data-only contract, but it is **not immunity**: DSH still has no
   lower-authority untrusted-data role and delivers the block in a user-role
   message, so natural-language prompt injection remains possible. Fix
   direction still needs DSH product work (data-only tool/context channel;
   user confirmation before consequential tool actions justified only by
   memory) plus adversarial end-to-end tests. **Do not claim injection-proof.**
3. **“Explicit writes only” is policy, not daemon-enforced consent**
   (security #7) — **DSH plugin-tool gate added in 0.2.6; daemon-level proof
   still open.** Every model call to `elefante_memory_remember` now opens a DSH
   approval card showing exact content/kind/workspace/verification question
   before any daemon request; only one explicit “Approve and save” proceeds,
   and deny/cancel/no-UI fail closed. Live delegated test proved a subagent’s
   write attempt returns “Delegated agents cannot approve Elefante memory
   writes. Nothing was saved.” with the canary recall `no_match` afterward.
   **Residual:** the daemon itself does not cryptographically require this
   user answer for direct token-holding MCP clients; a model with
   shell/filesystem tools could attempt to bypass the card using the same-user
   token. Daemon-enforced pending proposals/HOME confirmation and shell
   containment remain open.
4. **Stale public storefront is commercially dark** (virality #8): live detail
   pages still serve 0.2.2, omit screenshots, and Discover excludes Elefante
   until npm publication. Fix direction: npm auth/publication by owner, site
   rebuild, then verify 0.2.4 everywhere; until then the GitHub release and
   README are the canonical front door. Listing PR #26690 is open and clean;
   external rebuild/npm still pending.
5. **The only clickable CTA dead-ends** (virality #2): Discover absence, a
   stale 0.2.2 detail page, and an unstated daemon/workspace prerequisite.
   README receipt/quickstart reduces the confusion; external surfaces and
   first-run setup automation remain.
6. **Discover shopper + installed 0.2.2 ghost** (onboarding #2): same external
   surface. README now says explicitly that Discover misses it and points to
   Plugins → Installed plugins and the release URL.

## Other recurring high-priority findings

### Claims, evidence, and ROI (the “best ever” trap)

- 6/6 versus 0/6 is **answer reuse/plumbing**, not task efficacy or ROI; it was
  treatment-visible, non-blind, small, and memory-off agents still saw tool
  descriptions.
- Clean task pilots had no reliable lift (applicability 2/2 vs 1/2; metric and
  safe-save 2/2 vs 2/2; n=2 per arm); earlier contaminated claims are retracted.
- 24/27 paraphrase recall is a small self-authored development set, not a
  held-out benchmark; extra non-target evidence can inflate target-hit rates.
- Receipt latency/tokens and value per task are unmeasured; “intelligence per
  task” remains a metric definition, not a dollar result.
- BSL 1.1 is source-available with restrictions, not OSI open source; README and
  release notes should say this plainly. **No price or dollar ROI should be
  presented as validated.**

### Security, reliability, and backend hypotheses to test next

- Shared `autoClient` may cause a slow-recall/timeout cascade across concurrent
  agents; lack of single-flight/breaker and per-request workspace scoping.
- 100-way recall burst and 1,000-memory scale are untested; respect the 4 s
  fail-open deadline and measure p50/p95/timeout rate.
- Cancellation and stale callbacks may cross turns; no verify tests for
  workspace leakage under parallel agents.
- Verified write lacks stated atomic/versioned/idempotent crash semantics;
  TOCTOU between overlap search and commit; rollback may affect another
  writer's memory; concurrent remembers may duplicate or clobber.
- Recall-time conflict warnings are advisory and may be ignored; stale or
  superseded memory can win a top-k slot. Needs downstream-answer tests.
- Remember is a potential secret/transcript sink; content gate, redaction, and
  untrusted-provenance tier need enforcement.
- Loopback/origin/auth threat model needs an adversarial test harness; the
  plugin must not be called “private” solely because it is local.

### Onboarding and distribution

- One canonical 0.2.4 release/README demo with receipt, prerequisites, and a
  synthetic remembered rule would outperform pointing at stale 200-OK pages.
- A receipt/readiness view for “daemon up, workspace registered, version
  compatible, last recall outcome” is the top next UX addition beyond the
  native row.
- Windows/Linux setup claims are unverified; say macOS-tested today or test
  each platform.
- Keep the release/package/listing/tarball hashes aligned; do not advertise
  0.2.3 while pages serve 0.2.2.

## What this campaign supports saying

Supported now:

- “Local-first governed memory for DSH with explicit verified writes and
  automatic recall.”
- “A native recall receipt shows how many local memories were supplied, or why
  lookup was skipped.”
- Native delivery and tests: 15/15; live receipt observed; fail-open design.

Not supported yet:

- “Best viral plugin ever made.”
- “Proven productivity gain,” “measured ROI,” “saves $X/task,” or dollar value
  per intelligence/task.
- “Prompt-injection safe,” “unbypassable local security,” or “fully audited.”
- “Works out of the box for everyone” while daemon/workspace prerequisites,
  npm publication, and independent user validation remain unresolved.
