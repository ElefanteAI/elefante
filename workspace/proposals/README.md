# `workspace/proposals/` — Active designs and retained design records

Draft PRDs and partially implemented designs live here. A shipped proposal may
remain only when its rationale is still needed by developer tests or evaluation
fixtures; it must be marked **RETAINED DESIGN RECORD**, excluded from active
planning/retrieval, and defer to the released `docs/` contract.

## What lives here

| File | Status | Promotes to |
|------|--------|-------------|
| [`installer-procedure.md`](installer-procedure.md) | RETAINED DESIGN RECORD — pre-release rationale; not current product guidance | Current behavior is documented in `docs/how-to/install.md` |
| [`ide-integration-surface.md`](ide-integration-surface.md) | PARTIALLY IMPLEMENTED — shared runtime and compatible adapters shipped; additional certification is Upcoming | Released integration behavior is documented in `docs/how-to/configure-ide.md` |
| [`session-intelligence.md`](session-intelligence.md) | RETAINED DESIGN RECORD — the opt-in metadata-only product surface shipped in v2.13.0; current contracts live in token, architecture, dashboard, and operator docs | Current behavior is documented in `docs/reference/token-intelligence.md` and related shipped references |
| [`session-intelligence-activation.md`](session-intelligence-activation.md) | RELEASED AND INSTALLED — SI-1–SI-5 pass within recorded boundaries; official v2.15.0 records consented MCP estimates. No provider-billing or task-value claim | Existing token/architecture references and HTML dashboard guide own behavior; this PRD preserves local acceptance and links to the verified release follow-through |
| [`retrieval-effectiveness.md`](retrieval-effectiveness.md) | NORTH STAR — one bounded causal-repair experiment; the first evidenced failed stage chooses the implementation; representative lift and customer promotion remain gated | `docs/reference/task-intelligence.md` when shipped |
| [`memory-identity.md`](memory-identity.md) | DEFERRED DESIGN REFERENCE — no schema work unless a bounded experiment proves state/scope ambiguity causes task failure and read-only resolution improves it | `docs/reference/memory-identity.md` when shipped |
| [`four-action-product-lifecycle.md`](four-action-product-lifecycle.md) | APPROVED — SHIPPED CORE / FULL ACCEPTANCE PENDING — product defaults, complete six-scenario exact-package execution, and release evidence remain gated | Product and operating references when the exact artifact is accepted and shipped |
| [`integrations/agent-zero.md`](integrations/agent-zero.md) | Integration target draft | `docs/reference/integrations/agent-zero.md` if shipped |
| [`tool-consolidation.md`](tool-consolidation.md) | EXPLORING — current 18-tool customer surface → smaller-surface hypothesis; no approval or implementation | `docs/reference/tools.md` only if later proved and shipped |
| [`host-coverage.md`](host-coverage.md) | IMPLEMENTED ON `main` — NOT RELEASED — Grok CLI, Pi and DeepSeek Harness adapters, manual paths for Devin, JetBrains, Agent Zero and Cloudroom, and the live proof (PLANNING §6.6) are done; the release waits for a version decision | `docs/how-to/configure-ide.md` and `agents/manifests/ide-integration.yaml` as each host ships |

## Lifecycle

A proposal here is **design intent**, not a released contract. Status is a frontmatter field, not a folder. When a proposal ships:

1. Author the canonical `docs/reference/<name>.md` from the proposal body.
2. Update CHANGELOG `### Added` referencing both the new spec and the deleted draft.
3. Delete the proposal with a `### Removed` record, unless a maintained
   developer test or evaluation still needs its design rationale. In that
   exceptional case, mark it retained and remove it from active retrieval.

## Authority

A proposal here has **no contract authority**. The shipped spec in `docs/reference/` is the contract; this folder is intent.

## Boundaries

- **Not a released-product authority.** Once shipped, `docs/` and source own
  the contract. A retained record exists only for historical rationale.
- **Not for ideas** — those live in [`../PLANNING.md §4.1 Backlog`](../PLANNING.md).
- **Not for rejected proposals** — rejections move to [`../decisions/ADR-NNNN-rejected-*.md`](../decisions/) when the ADR backlog is migrated.
