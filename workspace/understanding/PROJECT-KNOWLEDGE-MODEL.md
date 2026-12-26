# Elefante project knowledge model

Prepared 2026-12-26 from seven independent read-only subagents plus root probes.
Evidence IDs refer to [`evidence-register.md`](evidence-register.md); the
agent record is [`independent-agent-review.md`](independent-agent-review.md).
Claim labels are `[E## · type · confidence]`; “tested” means a test/probe ran,
not that an independent party verified it.

> **Post-audit remediation (same day, 2026-12-26):** The factual snapshot below
> is what the review found before remediation. Release-feed and documentation
> contradictions were then fixed: all DSH plugin releases are GitHub
> pre-releases (`latest=false`) so `/releases/latest` resolves to **v2.18.1**
> installer assets; core docs/plugin **0.2.14** (developer preview, truthful
> requirements, refreshed DSH screenshots) merged in PR #87 (`68880ac…`);
> `elefante.ai` and `/docs` moved from v2.15.2 to **v2.18.1** in PR #31
> (`4070dad…`, live verification recorded at `1af921a…`); stale screenshots,
> version/requirement claims and website dependency audit blockers were fixed.
> Remaining gaps in §8–§10 still apply, notably no published daemon includes
> the plugin's main-only recall fixes, Pillow audit #66, unauthenticated Home
> reads, unproven real-DSH approval/raw-guard E2E, and unproven external
> adoption/outcome lift.

## 1. Decision Surface

| # | Decision | Recommended direction | Supporting evidence | Confidence | Strongest falsifiable reversal condition |
|---|---|---|---|---|---|
| D1 | Continue funding this as a product? | **Capped 30-day validation tranche only; no feature/host expansion or paid marketing.** | 0 stars/forks, 74 plugin downloads/13 releases, npm404, no independent users; clean task pilots null/mixed; Task Intelligence 1/12 vs1/12 lift0.0 [E24–E25, E28 · observed/tested/documented · High] | High | Within 30 days ≥5 external installs, ≥3 decision-changing recalls, ≥2 week-2 returns, and at least one independent outcome where the effect interval excludes zero → fund next tranche. Miss (<3 installs by day14; <3 recalls, <2 returns by day30) → park commercial build. |
| D2 | Product scope? | **DSH plugin + minimal daemon/Home only; freeze other hosts, advanced tools, icon/site/release polish.** | DSH plugin is ~1.1k LOC/30 tests; project is 43k source/41k test LOC/18 tools with host proof P1/P2 only; DSH native already covers session continuity/AGENTS.md/search [E07, E26, E34 · observed/documented · High] | High | ≥3 active users pull for one named second host or a non-wedge feature → add only that; if DSH listing/daemon prerequisite cannot be met in 14 days → park auto-recall. |
| D3 | Fix trust before promotion? | **Yes. Fix/decide Home read auth, prove approval/raw guard/receipts in real DSH, address Pillow audit; until then no “private/verified” marketing.** | Home `/api/graph` unauth 200; guard/approval mock-only or unexercised; user-role injection open; audit red; control-grant bypass already fixed [E03, E06, E12, E18–E21 · observed/implemented · High] | High | Formal single-user-only, user-authored-only threat model accepted and tested, all real-DSH trust E2E green, audit green/accepted → narrow launch with explicit limits may proceed. |
| D4 | Distribution and version truth? | **One release unit/channel: publish a daemon containing the required fixes, make latest/README/site agree, then npm/Discover listing; stop new plugin releases.** | `/releases/latest`→plugin tag; site v2.15.2 vs repo v2.18.1; plugin requires main-only fixes absent from v2.18.1; installed runtime hybrid; web profile stale raw row [E14–E17, E28, E33 · observed · High] | High | npm/Discover live with exact current version and ≥half of pilot users install unaided within 14 days → keep channel; otherwise concierge-only then drop marketplace work. |
| D5 | What evidence decides value? | **Pre-register a 5-user field pilot plus an independent paired task comparison against AGENTS.md + session search; no ROI claims before it.** | Existing evidence is self-authored/post-hoc/n=2 arms; answer reuse6/6 is mechanism only; outcome lift unproven [E24–E25, E28 · tested/documented/observed · High] | High | Externally run, pre-registered paired tasks show effect excluding zero on declared outcomes **and** two users commit budget/contract → expand. Flat/null → fold into Home, drop standalone value claims. |

## 2. Project Purpose

- **Origin:** local, private, zero-cost memory for a stateless coding assistant (“Bob”); earliest design was narrower than today’s multi-host governance platform [E01, E26 · observed · High; git history cited by domain expert].
- **Current purpose:** a “second brain” for AI tools: persist durable preferences/decisions/constraints/lessons locally and supply a governed subset to agents; Home supports inspect/correct/recover [E01, E08 · implemented/documented · High].
- **Users/stakeholders:** individual developers using several MCP agents; potentially teams/regulated buyers; Elefante Home owners; DSH users. **Payer is unproven**; site offers free personal use and contact-only commercial support; no public price/customer evidence [E28–E29 · observed · High].
- **Success criteria:** repeated useful recall that changes real decisions, trust/consent/audit/recovery, retention, outcome lift vs native alternatives, willingness to pay. Current evidence establishes interface mechanics and narrow answer reuse, not outcome/retention/revenue [E24–E25, E28 · tested/observed · High].

## 3. System Structure

- **One daemon process** (`~/.elefante/app/current`, launchd KeepAlive) owns loopback `:8765` and `:8000`; live PID15213. It hosts MCP (18 tools/2 prompts by default), FastAPI/Starlette auth, control routes, and Home snapshot API [E01–E03, E14 · observed/implemented · High].
- **Stores/retrieval:** local SQLite vectors + Kuzu graph, FastEmbed `thenlper/gte-base`; bounded hybrid selector ≤3 memories/450 tokens, fail-closed on overflow; verified write/correct/recover coordinates stores with locks/read-back/rollback, but is compensation not a transaction; legacy `action=add` bypasses wrapper [E05, E08–E09 · implemented · High].
- **Trust zones:** `/mcp` and `/events/*` bearer/Host/Origin guarded; `/health` open; `/control/session` bearer-gated when auth enabled; Home `/api/*` read-only snapshot but unauthenticated; `/control/*` grants are short-lived and origin-bound [E02–E04, E21 · observed/implemented · High]. Loopback is not a user boundary.
- **DSH plugin:** direct HTTP MCP client + 2 focused tools. Auto-recall runs on `agent/pre-step`, sends question/workspace, injects quoted evidence with random boundary; native receipt metadata via `source`; approval card before writes; credential guard; raw namespace guard/restrict; startup/agent warmup and cold/warm deadlines [E05–E06, E18–E23 · implemented/tested · High].
- **Home:** derived snapshot reader/search, not live DB viewer; refresh only via authenticated DashboardOpen or verified writes; no user auth on read APIs [E04 · observed · High].
- **Installers/hosts:** setup adapters for multiple hosts; DSH adapter now emits authenticated stdio bridge on main; installed runtime still has old adapter; host proof stops at P1/P2, not model-driven P3 [E15, E33–E34 · observed/documented · High].
- **Rationale:** local-only, fail-open recall, explicit writes/approval, visible receipts, rollback/governance; breadth of hosts/tools grew ahead of proof and maintainability [E26–E27 · observed/inferred · Medium-High].

## 4. Verified Current State

- **Live:** plugin release `0.2.13` (GitHub/README logo correction) merged in PR #86 (`5195887…`), published (`ce2fcd66…`) and installed from the public tarball at access time; installed/source icon hashes match (`icon-256` `47f4d0f5…`, `icon.svg` `3ba13a43…`). Daemon live PID15213, health `ok`, MCP/control auth live-verified; Home reads unauthenticated [E02–E03, E14, E21, E32].
- **Installed runtime does not match its manifest:** `elefante-build.json` claims v2.18.1/source 3f05223; deployed `daemon.py` hash equals HEAD and differs v2.18.1; key files hot-applied; bundled installer is pre-stdio old copy [E14, E33 · observed · High].
- **Tests and CI:** CI Python 1,351 passed/14 skipped and dashboard pass; Production Dependency Audit red on Pillow13.0.0 (#66); local backend known baseline failures remain; plugin **30/30** local, 27 behavioral+3 packaging, all mock/fake-DSH, absent from CI; repo `.venv` lacks fastembed/onnxruntime and skips3 parity tests [E11–E13 · tested/observed · High].
- **Security:** control-session forged-Origin bypass fixed (401 Origin-only, 200 bearer+Origin); raw guard, approval-card/verified-Remember E2E, rendered receipts, daemon-level approval, Home read auth, semantic injection remain unproven/open [E06, E18–E21 · observed/implemented · High].
- **Reliability:** warm recall ~120–200ms after warmup; cold first recall baseline 3.35s fixed by warmup; 4s budget lost 33/100 identical/26/80 varied under burst; 6s covered both in one sequential run; daemon stable, 241/241 completions [E22–E23 · observed/tested · High with caveats].
- **Value:** answer reuse 6/6 vs0/6 earlier control; paraphrase24/27 tuned on same set; clean pilots applicability2/2 vs1/2, other tasks null; historical Task Intelligence holdout 1/12 vs1/12 lift0.0 (input−16.3%); no independent outcome/retention/ROI [E24–E25 · tested/documented · High].
- **Distribution:** 0 stars/forks/watchers; 80 plugin downloads across14 plugin releases in ~19h; npm404; Discover absent; listing #26690 merged for0.2.10, #26941 open for0.2.13; live page/website stale; `/releases/latest` redirects to plugin tag [E16–E17, E27–E28, E30 · observed · High].
- **Docs/icon:** 0.2.13 uses the actual GitHub/README black logo with simple `<title>Elefante</title>` and a decoded byte-comparison test; old screenshots remain stale. Root README version/link, stale Home-control text, readiness/launch/value/benchmark warnings were corrected in the same PR; CI Python/dashboard/platform builds pass, only Pillow audit red [E12, E31–E32 · observed · High].

## 5. Critical Decisions (already made)

1. **Local-only memory, no cloud dependency** — privacy/zero-cost rationale; tradeoff: local runtime, model load, ~0.55–0.69GB RSS, no sync/team service [E01, E22 · implemented/observed · High].
2. **Explicit writes + approval, no automatic capture** — trust/control; tradeoff: activation friction and empty-memory cold start [E19, E36 · documented/implemented · High].
3. **Focused DSH plugin hides 18 raw tools; 2 tools + receipts** — reduces model surface and shows evidence; tradeoff: bypass analysis, loader/raw E2E unproven, feature duplication [E05–E06, E20 · implemented · High].
4. **Governed selector/fail-open recall; strict project registry** — bounded evidence and isolation; compatibility mode remains unscoped and receipts imply scope [E08, E10 · implemented · High].
5. **BSL 1.1 source-available license** — protects competitive memory-as-a-service until2029; limits open-source adoption/contribution [E29 · documented · High].
6. **Multi-host/18-tool platform ambition over narrow wedge; rapid release cadence** — attempted to capture market breadth; evidence instead favors DSH wedge and frozen scope [E26–E27, E31 · observed/inferred · Medium-High].
7. **Rejected earlier approaches (with reasons):** automatic task capture/passive memory (trust/cost); memory as source of truth independent of current evidence; claiming task lift from answer reuse; claiming injection immunity; treating loopback or plugin approval as enterprise security. Negative/retracted pilots preserved in value memo/readiness [E18–E19, E24–E25 · documented · High].

## 6. Essential Knowledge

- **Recall vs retention vs outcome:** supply of relevant saved evidence is not answer correctness, task success, retention, or ROI; measure each separately [E08, E24–E25 · tested/documented · High].
- **Evidence vs instruction:** stored memory is untrusted quoted data, never authority; DSH still delivers it as user-role context, so injection cannot be structurally eliminated by this plugin [E18 · documented/implemented · High].
- **Authentication ≠ authorization ≠ approval:** bearer stops unauthorized callers; plugin approval gates DSH-tool writes only; raw MCP/bearer holders and shell access can bypass [E02, E19–E21 · observed/documented · High].
- **Loopback ≠ user boundary:** local processes/other OS users can reach ports; Home read auth is needed for shared hosts [E03, E14 · observed · High].
- **Strict vs compatibility project modes:** only strict resolves scope; receipts/UX must not imply workspace scope in compatibility [E10 · implemented · High].
- **Snapshot vs live:** Home shows redacted derived data, not live memory; stale until refresh [E04 · observed · High].
- **Version/release truth:** plugin and daemon are separate artifacts; PR/merge/release/tag/site/npm can disagree; check actual hashes and tag ancestry before “installed/current” claims [E14–E17 · observed · High].
- **DSH baseline:** native sessions/AGENTS.md/search cover continuity; Elefante must justify cross-host curated governance and visible receipts [E07 · documented · High].
- **Evaluation hygiene:** pre-registration, blind scoring, held-out tasks, negative findings, and effect intervals are necessary; prior positives were retracted after hidden-test exposure [E24–E25 · tested/documented · High].
- **License/commercial:** BSL restrictions and unproven payer shape the business model; not legal advice [E29 · documented · High].

## 7. Discoveries and Lessons

- **Visibility works as a wedge:** native receipts/no-match receipts address “I don’t see it”; receipt metadata is observed, but real rendered UI remains unverified [E06 · observed · High].
- **Cold-start was a false-failure source:** lazy FastEmbed/Kuzu load made first recall look dead; startup warmup and cold budget fixed measured latency [E22 · observed/tested · High].
- **Concurrency bug was real:** shared graph store closed under concurrent calls before fix; invocation fence stabilized 100-way bursts [E22 · tested/observed · High].
- **Security review paid off:** forged-Origin control grant was reproducible and is now closed; Home read exposure and raw/approval bypass are the remaining trust debt [E03, E19–E21 · observed · High].
- **Testing can be decorative:** mock/fake tests + absent CI + size/label proxy for icon produced false confidence; warmup guard test is non-binding; prior hidden-test contamination invalidated positives [E11, E23–E25, E32 · observed/tested · High].
- **Branding overfit:** two icon corrections and verbose SVG/CHANGELOG/README notes spent attention on a decision with little value; actual GitHub/README logo was the authority [E31–E32 · observed · High].
- **Documentation volume ≠ understanding:** 1,327-line readiness journal, 2,636-line changelog, stale launch kit/benchmark headlines caused contradictions and false provenance; logs must be separated from current truth [E27, E31 · observed · High].
- **Demand is the missing signal:** engineering activity cannot substitute for external users; public counts and null pilots point to a capped validation test, not launch [E24–E28 · observed/tested · High].

## 8. Contradictions and Risks

| Risk/contradiction | Evidence | Confidence | Consequence |
|---|---|---|---|
| “Private”/“governed” vs unauthenticated Home reads and plugin-only approval | `/api/graph`200 without auth; approval/model mock-only; injection open [E03, E18–E20] | High | Shared-host breach or bypass; cannot market enterprise/private assurance. |
| Published daemon vs plugin requirements / runtime manifest | v2.18.1 lacks fixes plugin requires; deployed hash=HEAD≠v2.18.1; latest redirects plugin [E14–E17] | High | A new user cannot follow official steps to a consistent known-good pair. |
| “Native receipts proven” vs metadata-only evidence | live session metadata/tests exist; no rendered UI screenshot/real-DSH E2E [E06, E11] | High | Signature UX may break in real host; retention case unproven. |
| Stress evidence vs shipped auto-recall | 4s/6s numbers from 0.2.10 direct Recall harness; one sequential run; p955s [E22–E23] | High | Tail may still produce skip notices; not release-default E2E. |
| Many tests/CI “green” vs red audit/plugin outside CI/skips | 1,351 pass; audit red; plugin tests not in CI; 3 parity skips;7 known local failures [E11–E13] | High | False release confidence; dependency/reproducibility risk. |
| Answer reuse/paraphrase vs task value | 6/6 reuse,24/27 tuned; pilots null/mixed; holdout lift0.0 [E24–E25] | High | ROI/productivity claims unsupported; activation may be low. |
| Low demand vs high release/feature churn | 13 releases/19h,0 stars,74 downloads,43k LOC [E27–E28] | High | Opportunity cost; version drift and support burden worsen. |
| Icon/docs corrections vs unresolved slop | 0.2.13 fixes icon/claims; screenshots still old0.2.2; other docs still stale [E31–E32] | High | User trust erodes; cannot tell current from historical. |
| License/free substitutes vs monetization | BSL competitive restriction; free AGENTS.md/session search/MCP memory market; no payer [E07, E29–E30] | Medium-High | Limited standalone TAM; likely Home feature/funnel. |

## 9. Knowledge Gaps (ranked by decision impact)

1. **External demand, activation, retention, task lift, willingness to pay** — no independent users/trials/prices. Determines D1/D2/D5.
2. **Real-DSH trust loop E2E** — approval card/deny/approve, on-demand raw guard, rendered receipts/no-match rows, daemon-level approval or explicit shell containment. Determines D3.
3. **Published release coherence** — a daemon tag/installer containing required fixes; latest/npm/Discover/site/screenshot consistency. Determines D4.
4. **Home read-access threat model** — user-auth implementation vs formal single-user acceptance. Determines D3 and “private” claim.
5. **Reproducible CI/environment** — Pillow CVE remediation/acceptance, plugin tests in CI, fastembed in checkout, baseline failures. Determines release integrity.
6. **Compatibility-mode scope and receipt meaning; overlap details; writer transaction failure modes; host P3/certification.** Important but secondary until D1–D4.

## 10. Prioritized Next Actions

| Priority | Action | Expected outcome | Dependencies | Measurable verification |
|---|---|---|---|---|
| P0 (days0–3) | **Freeze releases/features/branding; fix release truth.** Publish a daemon tag/installer containing recall fixes, make README/site/latest agree, and either mark plugin tags appropriately or keep explicit daemon links. | A newcomer reaches a consistent known-good daemon+plugin pair. | Release authority; audit decision. | `releases/latest` and README point to same daemon tag; tag files contain commits `b5a40fa`/compound fix; site/root docs show same version; fresh install reaches `/health`+receipt. |
| P0 | **Resolve red audit and reproducibility.** Patch/remove Pillow13 or document signed reachability/risk acceptance; put plugin tests in CI; install fastembed/onnxruntime in test env; add binding warmup guard spy. | CI can be honestly called green and warmup fence guarded. | Dependency decision; CI budget. | All quality/audit jobs green; plugin test job runs in CI; warmup test fails if guard removed; no unexplained baseline failures. |
| P0 | **Close/decide trust blockers:** implement Home read auth (or explicit tested single-user threat model); run fresh-DSH E2E for approve/deny/raw-on-demand guard/native receipts; decide daemon-enforced approval vs documented shell containment. | “Governed/private” claims bounded by evidence. | Threat-model/product decision; real-DSH harness. | Unauth `/api/graph`→401 or signed single-user acceptance; E2E artifact+screenshots; injection canary test; README claims match results. |
| P1 (days4–14) | **One distribution path:** npm/Discover listing for0.2.13, recapture0.2.13 screenshots, clean web-profile legacy raw row and deploy new installer in release. | Unassisted install possible; stale assets removed. | P0 release truth; npm credentials/upstream. | npm exact version resolves; Discover/listing shows0.2.13 asset; ≥50% of 5–10 pilot installs unaided; no 401 raw loops. |
| P1 (days4–30) | **Capped 5-user field pilot** with 15-min interviews and receipts/retention metrics. | Decide D1/D2/D5 with real usage. | Trust/distribution P0/P1. | ≥5 external installs, ≥3 decision-changing recalls, ≥2 week-2 returns; else park/drop per D1 thresholds. |
| P1 (weeks4–10) | **Independent pre-registered paired evaluation** against AGENTS.md+session search; freeze tasks/outcomes/analysis; publish raw results. | Outcome/ROI evidence or honest null. | Pilot; external evaluator. | ≥30 held-out paired tasks, blinded scoring, effect+CI; replicate or report null; no value claim otherwise. |
| P2 | **Documentation debt cleanup:** archive readiness as journal; move plugin releases out of `[Unreleased]`; collapse stale launch/benchmark proof; remove superseded claims; keep one source of truth. | Lower audit cost and contradiction risk. | None. | No current-status doc cites superseded metrics; version strings agree; archived docs banner-marked. |

**Stopping assessment:** Essential findings have ≥2 independent supporting sources
(root + independent agents) where available. Remaining gaps are explicit and
mostly external/product decisions (D1–D5); additional code reading is unlikely
to alter the top three decisions. Intensive discovery stops here; proceed to
the P0 gates before more implementation.
