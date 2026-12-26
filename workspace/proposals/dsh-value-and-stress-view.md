# Elefante DSH memory — stress, red-team, and high-value view

> **Superseded historical memo (0.2.11).** Current evidence and decisions:
> [`workspace/understanding/PROJECT-KNOWLEDGE-MODEL.md`](../understanding/PROJECT-KNOWLEDGE-MODEL.md).

Date: 2026-12-26. Scope: plugin **0.2.11** released (PR #84, merge `c3be0ba`)
and installed from the public tarball; daemon/Home hardening live on PID
15213. This is a decision memo, not marketing copy.

## 1. High-level view

**Verdict:** Elefante memory for DSH is a credible **high-value tool for a
narrow, governance-heavy local power user**, and a promising **feature wedge
for Elefante Home** — not yet a proven venture-scale product or a broadly
trustworthy memory system.

The valuable job is not “remember everything.” DSH already keeps session logs
through compaction, loads `AGENTS.md`/`CLAUDE.md`, and offers session
references/search. Elefante's differentiated job is **curated, workspace-scoped
project decisions and lessons, surfaced as visible evidence, with
approval-gated writes, local transport authentication, and correction/rollback
paths**. That is a real gap in DSH for evolving lessons with provenance, but it
is narrower than “AI that never forgets.”

**Investment recommendation (from the independent analyst):** cap the next
tranche at a few engineer-weeks plus 5–10 design partners; no paid marketing.
Pursue only if distribution and external retention clear the gates below;
otherwise fold it into Elefante Home as a free connector. Evidence supports
mechanism, not demand: **0 stars, 0 forks, 68 downloads across 12 releases,
npm 404, no independent users or revenue, and null/mixed clean task pilots**.

## 2. Stress test: what broke and what changed

Live read-only harness: `dsh-live-stress-0.2.10.mjs`; raw results:
`dsh-live-stress-0.2.10.json` (4 s budget) and
`dsh-live-stress-0.2.10-6s.json` (6 s budget). Workspace was the default DSH
workspace; daemon PID 5517 stayed stable throughout. No memory was written.

| Stage (warm deadline) | 4,000 ms (as shipped in 0.2.10) | 6,000 ms (new default in 0.2.11) |
|---|---|---|
| 100 identical concurrent recalls | **67/100** (33 aborted ~4.02 s; p50 3,729 ms) | **100/100** (p50 3,323 ms, p95 5,007 ms, max 5,058 ms) |
| 40 varied concurrent queries | 40/40 (p95 2,256 ms) | 40/40 (p95 2,000 ms) |
| 80 varied concurrent queries | **54/80** (26 aborted; p50 3,193 ms) | **80/80** (p50 3,117 ms, p95 4,204 ms) |
| 20 valid + 50 invalid auth requests | 20/20 valid; 50/50 invalid rejected (30×401, 20×403) | 20/20 valid (p95 1,045 ms); 50/50 invalid rejected |
| Health / PID / server errors | healthy, PID unchanged, no retrieval errors | healthy, PID unchanged, no retrieval errors |
| RSS (daemon) | ~0.55–0.58 GB warm → ~0.65–0.69 GB under load | ~0.58 GB warm → ~0.66 GB final |

**Debugging findings:**

- At 4 s, the daemon logged **241 query starts and 241 completions** — the 33
  client aborts were deadline misses, not dropped server work or a crash.
- Raising the default warm deadline to **6,000 ms** (cold grace remains 8,000
  ms; explicit configured deadlines stay strict) covers both burst tails on
  this loaded machine.
- This is 100 simultaneous MCP calls on one Mac with desktop background load,
  not 100 independent users; the 6 s run followed the 4 s run, so cache/JIT
  effects may contribute. It is still evidence that the old 4 s tail was not
  safe on a loaded host. Normal single-user fan-out is far lower.
- **Cost:** warm recall is ~120–200 ms, but the daemon holds **~0.55–0.69 GB
  RSS**, and 100-way p95 is ~5 s. The tool is not free.

### Reliability review findings and disposition

| Finding | Evidence | Status in 0.2.11 |
|---|---|---|
| Initialize/reconnect handshake ignored caller deadline | Client awaited `_ensureSession()` without signal; outer 200 ms probe waited client timeout 1,200 ms | **Fixed:** abortable wait; direct stalled-init test and stale-404 reconnect plugin test pass |
| Warm state ignored daemon restarts | Global timestamp stayed warm after daemon restart | **Partially fixed:** a failed warm call clears stale warm state for a cold next attempt; no daemon instance identity yet |
| Startup warmup outside graph-close fence | Warmup did not increment active invocation counter | **Fixed:** `active_work_guard()` fences warmup with tool calls; overlap test |
| Warmup materialized system specs | `_get_orchestrator()` always ensured baseline | **Fixed:** warmup uses `ensure_baseline=False`; first normal recall still ensures it; test |
| Warmup stampede from `agent/created` | 10 synchronous agents → 10 warmups | **Fixed:** single-flight; test fires two agents and sees one warmup |
| Blocked recalls misreported as unregistered workspace | All daemon `blocked` mapped to register notice | **Fixed:** only workspace/project blocks show registration advice; budget blocks show policy notice; test |
| README install URL pinned pre-auth 0.2.4 | Red-team inspection | **Fixed:** points at 0.2.11; version-match test |
| Installer emitted unauthenticated raw HTTP row | Round 27–28 | **Fixed:** authenticated stdio bridge + exact legacy migration; PR #83 merged |
| Compatibility-mode recall ignores workspace while receipt implies scope | Strict-only project resolution | **Open:** documented residual; not fixed |
| `keep_both` approval omits overlap payload | Approval detail shows choice only | **Open:** not fixed |
| No readiness/metrics/correlation/rate-limited auth logs | `/health` static; no latency/error instrumentation | **Open:** not fixed |

## 3. Red-team review: critical/high findings and what is actually closed

Independent reviewer inspected 0.2.10/0.2.11 code and live daemon.

| Finding | Disposition |
|---|---|
| **CRITICAL:** `/control/session` minted a 900 s write grant from forged Origin alone; `/control` escaped bearer middleware | **Fixed and live-verified:** Origin-only → **401 CONTROL_AUTH_REQUIRED**; wrong bearer → 401; valid bearer + allowed Origin → 200 grant. `/api/control-config` now returns read-only `CONTROL_CAPABILITY_REQUIRED`; direct Home cannot mint control. Tests added. |
| **HIGH:** Home `/api/graph` and `/api/search` readable without auth on loopback:8000; 20/20 memory nodes exposed | **Not fixed.** Verified `/api/graph` HTTP 200 (109,445 bytes). README/install/dashboard docs now accurately state loopback-only is not user authentication and require single-user isolation. This is a **blocker for shared-host or strong “private” claims**. |
| **HIGH:** raw write tools could bypass approval under DSH on-demand loading; loader/future tools outside 18-name mask | **Fixed in plugin code:** global `ctx.tools.guard` denies all `mcp__elefante__*` at execution; loader added to deny mask; unit tests cover loader/future/TaskIntelligence. **Not yet exercised in a real DSH on-demand load test.** |
| **HIGH:** all blocked recalls called “workspace not registered” | **Fixed:** classified; budget-policy test added; recall advice omitted for non-workspace blocks. |
| **MEDIUM:** canonical README install URL pinned 0.2.4 (no auth/approval) | **Fixed:** 0.2.11 URL + version-match test. |
| **MEDIUM:** warmup fan-out and understated stress tail | **Fixed:** single-flight; 6 s deadline; new stress artifacts published. |
| **MEDIUM:** compatibility mode ignores workspace scope while receipts imply it | **Open.** |
| **MEDIUM/LOW:** `keep_both` approval omits overlap set | **Open.** |
| **HIGH (architectural):** approval only enforced at plugin tool boundary; shell/token holders bypass; semantic injection still user-role | **Open**, documented. Needs daemon-enforced approval/shell containment and a lower-authority DSH data channel. |
| Plugin `daemonUrl` not loopback-enforced | **Open** (default loopback; custom URL can receive token). |

**Red-team verdict:** not ready to market as a “high-value, trustworthy memory
system.” Acceptable only as a local-first developer preview with explicit
limits. Blocker 1 was write-grant minting (now fixed); Home read exposure
remains; approval proof and independent value remain open.

## 4. “High-value tool” assessment

### Where value is real

- Approval card + visible native receipts + authenticated daemon + rollback /
  correction path is a coherent trust UX that free `AGENTS.md` and raw session
  search do not bundle.
- Real mechanism evidence: controlled answer reuse 6/6 vs 0/6; earlier
  concurrency crash 18/100 → 300/300; cold recall 3.35 s → ~0.17 s; native
  no-match receipt; user-visible receipts fix “I don’t see it.”

### Why the market/investment case is unproven

- **Distribution:** listing PR
  [#26690](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin/pull/26690)
  **merged** at `2697e6a` (0.2.10); a follow-up
  [#26941](https://github.com/awesome-dsh-plugin/awesome-dsh-plugin/pull/26941)
  points the entry at 0.2.11. The live page was still serving older
  0.2.2/0.2.4 assets at check time, npm is 404, no Discover presence.
  0 stars/forks, 68 release downloads across 12 releases (mostly self/test
  installs), no independent user retention or willingness-to-pay.
- **Substitutes:** DSH session logs, `AGENTS.md`/`CLAUDE.md`, session
  references/search, and 700+ memory plugins. Approval/receipts are a feature
  lead, not a moat; DSH could absorb them or add a lower-authority data channel.
- **Outcome evidence:** clean coding-task pilots were null/mixed; no measured
  productivity, time, or dollar savings. Do not quote ROI.
- **Cost to own:** 0.5–1+ FTE to hold quality; security/compliance review is
  quarter-scale; cross-platform and pre-1.0 DSH churn; memory footprint 0.6 GB.
- **Trust debt:** Home read exposure, daemon-level approval proof, semantic
  injection, no independent audit. One incident would damage a “governed
  memory” brand.

### Gates before more investment

1. **Distribution (days):** confirm rebuilt Home page shows 0.2.10/0.2.11;
   publish npm; recruit ≥10 non-team installs unassisted, ≥5 reaching a native
   supplied receipt.
2. **Retention (weeks 2–6):** 5–10 external users/teams; week-2/week-4 active
   use, memories in active workspaces, repeat recall, uninstalls. Bar: ≥5
   weekly-active external users or ≥40% week-4 return.
3. **Independent task value (weeks 4–10):** long-horizon tasks needing many
   stored lessons; compare against `AGENTS.md` + session reference/search, not
   memory off. Blind scoring of repeated corrections, constraint violations,
   time/tokens, success. Flat result → free connector, not standalone product.
4. **Trust closure:** fix Home snapshot authentication (or enforce Unix-socket
   / token-gated Home), real-DSH on-demand raw-tool guard test, external
   injection test matrix, daemon-level approval/shell containment, green
   audits.
5. **Willingness to pay:** 5 design partners → 2 committed team-governance
   pilots; none → fold into Home.

## 5. Review / next actions

- Keep this as a **capped learning wedge**, not a paid standalone launch yet.
- Before any “private/governed” marketing: fix Home read authentication; test
  raw guard in a fresh real DSH on-demand load; remove 0.2.4 from stale page by
  rebuilding; capture 0.2.11 screenshots/recording.
- Publish only the honest wedge: visible recall/no-match receipts, approval
  before DSH-tool writes, authenticated local daemon, documented limits.
- 0.2.11 is released (`dsh-plugin-v0.2.11`, SHA-256 `01362780…`) and installed;
  the 0.2.11 listing update PR #26941 awaits upstream merge/rebuild. PR #26690
  (0.2.10) merged, confirming the listing path works; the live page build still
  lags. Live 0.2.11 public install: PID 15213, warmup 752.9 ms, native receipt
  2 memories / 1,927 chars, fresh random boundary, preamble present, 0 tools;
  Origin-only control probe →401, valid bearer →200.
