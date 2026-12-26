# Independent investigation record

Seven subagents were launched in parallel on 2026-12-26 with separate contexts,
read-only briefs, and no access to each other's outputs. They returned findings
before the root compared them. They share an AI model family and are **not** an
external audit; their claims were cross-checked against root probes and source.

| Role | Agent | Distinct contribution | Key unanswered question |
|---|---|---|---|
| Architect | understand-architect | Hybrid installed runtime vs release manifest; one process serves MCP+Home; cross-store writes are compensation not transaction; Home is snapshot service; 18-tool core narrower than surface. | Should approval become daemon-enforced or is client-side gating sufficient for single-user threat model? |
| Engineer | understand-engineer | Live auth/control probes; plugin 30/30 mock-only/CI-absent; repo venv lacks fastembed (3 parity tests skipped); deployed runtime hashes HEAD not v2.18.1; real-DSH approval/guard not exercised. | In real DSH with a raw MCP server configured, do `tools.restrict`/`tools.guard` truly block `load_tools`/future tools without breaking focused tools? |
| Researcher | understand-researcher | DSH native session/reference/search baseline; `releases/latest` broken; site v2.15.2; plugin depends on main-only fixes absent from published v2.18.1; npm404/unrelated `elefante-mcp`; 0 stars; BSL; competitors. | Verified external adoption/retention and independent task lift. |
| Red Team | understand-redteam | Icon metadata/provenance false and test overfit; storefront old hexagon; readiness/benchmark/launch kit/CHANGELOG contradictions; stress+receipts evidence scope; raw guard fails open; compatibility scope; superseded proof still cited. | Demand beyond DSH native; trust wedge under same-user shell/token; activation path without building main. |
| Domain Expert | understand-domain | Origin was a narrower coding-assistant memory; governance machinery is real; “governed” is single-user procedural trust; answer reuse ≠ task value; explicit-only capture raises activation cost. | Does memory change accepted outcomes vs AGENTS.md/session context; who pays; do users save/use/return? |
| Quality Analyst | understand-quality | Evidence scorecard: auth/control Grade B; approval/guard B−; receipts D; warmup B−; stress B−; value C−; release/icon B+; CI C+; docs D. Warmup guard test non-binding; stress run 0.2.10 budget override; 1,351 Python pass but audit red and JS tests outside CI. | Real-DSH+CI proof, trust-boundary proof, independent pre-registered value trial. |
| Strategist | understand-strategist | “Rigorously engineered pre-product”; 30-day validate-don’t-expand plan; freeze releases/features/icon; fix Pillow/Home auth/version truth; one distribution channel; 5-user pilot with explicit kill criteria. | Do 5 external users reach repeat, decision-changing use within 30 days? |

## Agreements (high confidence)

1. The strongest asset is the focused DSH plugin with receipts + approval-gated writes; trust/control auth fixes are real.
2. External demand and task-outcome lift are unproven; evidence is small/self-authored; public adoption near zero.
3. Distribution/version truth is broken: plugin needs main-only daemon fixes; latest release points to plugin; site/docs versions disagree.
4. Trust is partial: Home reads unauthenticated; approval plugin-only; raw guard and approval UX lack real-DSH E2E; injection open.
5. Documentation/process has substantial slop and old proof is repeatedly re-cited as current.

## Genuine disagreements / prioritization tensions

- **How much to invest before stopping:** strategist allows a tightly capped 30-day 5-user pilot after P0 fixes; red team/quality would first require trust/distribution closure and treat current evidence as preview-only. Root recommendation: fix version/distribution truth and trust blockers, run the capped pilot; do not broaden product.
- **Which icon is canonical:** 0.2.12 messages claimed the teal installer elephant matched GitHub; red team/root visual check showed GitHub/README uses the black full elephant+molecule+ELEFANTE logo. Resolved by using README/GitHub logo in 0.2.13; 0.2.2 screenshots remain stale.
- **Receipts observed vs proven:** sessions contain receipt metadata and tests assert it; no rendered-UI screenshot/recording exists. Treated as observed metadata + fake tests, UI unverified (not a contradiction once scoped).
- **Stress scope:** JSON numbers are internally consistent, but run targeted 0.2.10 direct Recall with a harness-overridden budget; not the shipped 0.2.11 default nor auto-recall end-to-end. Kept as latency evidence only.
- **Task Intelligence holdout:** old (Aug 2026) and diagnostic/tuned, so weak as current proof; still sufficient to reject any present “task lift proven” claim.

## Root verification performed after agent returns

- `releases/latest` 302 → plugin v0.2.12; website shows v2.15.2; npm plugin 404/`elefante-mcp` 200; 0 stars/forks; 74 plugin downloads/13 releases; listing #26690 merged/#26941 open.
- Deployed daemon hash equals HEAD and differs v2.18.1; repo `.venv` lacks fastembed/onnxruntime.
- Root README/GitHub visual comparison; full holdout row at `PLANNING.md:810`; stale control text in `view-dashboard.html`; stale readiness front matter/launch kit/benchmark headline.
- Cross-checked the 4s/6s stress JSON and harness against daemon logs; accepted quality caveats.
- After the review corrections, 0.2.13 was published/installed (`5195887…`/`ce2fcd66…`), installed/source icon hashes match, and the Python link test caught missing evidence-target commits before passing on `8d15e74`.
- Post-audit completion (2026-12-26): core PR #87 merged (`68880ac…`) and
  plugin `0.2.14` released/installed (`2d249eb9…`) as a prerelease with truthful
  developer-preview requirements and refreshed real-DSH screenshots; all 15
  plugin releases are prereleases with `latest=false`, restoring
  `/releases/latest` → v2.18.1 installers. ElefanteUI PR #31 (`4070dad7…`)
  promoted the site/guide to v2.18.1; exact production verification passed at
  `4070dad7…` and docs record `1af921a…`, Production Smoke and Website CI
  passed, and website dependency audits were remediated. Open gaps remain:
  Pillow CVE #66, no published daemon with main-only plugin fixes,
  unauthenticated Home reads, unproven real-DSH approval/raw-guard E2E, and
  unproven external adoption/outcome lift.

## Limitations of this review

- No external human interviews, no paid-user data, no independent security audit or blinded evaluation.
- No full fresh-DSH clean-install/restart test or real approval-card click-through was performed here.
- Some external market evidence relies on GitHub/npm/site fetches; one web search failed (HTTP 402), so competitor/market coverage is incomplete.
