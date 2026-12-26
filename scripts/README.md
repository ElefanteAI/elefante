# scripts/

> **Audience:** developers, release engineers, and support operators. Customer
> procedures live in `docs/how-to/`; this catalog documents the implementation
> and verification entrypoints behind them.

Direct operator entrypoints. Logic that belongs to the runtime lives in `src/`. Anything a human, CI job, or packaging flow runs directly lives here.

## Philosophy

Every script answers one stated question. If you cannot say the question, do not run it.

A script with no documented question is a leak. Two valid resolutions, in order:

1. **Document the question.** Add it to the table for its directory in this file.
2. **Delete it with a record.** Add a `### Removed` entry to `CHANGELOG.md` naming the script, the reason (`resolved`, `superseded by X`, `abandoned`, `one-time task complete`), and the commit. Deleting without a record is itself waste.

Authority for which script to reach for: [`agents/orchestrator.md`](../agents/orchestrator.md).

## Operator Flow

```
INSTALL    →   VERIFY INSTALL    →   OPERATE    →   DEBUG (only if compendium says so)    →   RELEASE
setup/         verify/               lifecycle/     debug/, privileged/                       ci/, pipeline/
```

## Installation Verification Ladder

Run top-down. Each step is faster but narrower. `install.py` already runs steps 1 and 2 automatically at the end of installation; the ladder exists so any operator can re-prove install health any time.

| Step | Script | Proves |
| ---- | ------ | ------ |
| 1    | `verify/verify_health.py` | Paths, imports, config load. No DB, no server. |
| 2    | `verify/verify_mcp_handshake.py` | The CLI proves a real customer JSON-RPC initialize; its reusable doctor path verifies live Recall capability without exposing context. Installer-only `--installation-acceptance` additionally proves one generated project-scoped memory through Recall, removes it, verifies absence, creates a verified backup, and writes a private content-free receipt. |
| 3    | `verify/verify_e2e_tests.py` | Full live tool/prompt surface in an isolated temp install — the **self-protocol** (see [`docs/reference/self-protocol.md`](../docs/reference/self-protocol.md)). |

If step 1 fails, step 2 cannot help. Do not skip steps.

## Placement Rules

| Directory | What lives here |
| --------- | --------------- |
| `setup/` | Bootstrap and first-run before runtime is healthy |
| `verify/` | Maintained proofs of a shipped contract |
| `lifecycle/` | Safe operational control of the running system or its durable on-disk state |
| `pipeline/` | Data extraction and snapshot generation for downstream consumption |
| `ci/` | Release, packaging, and doc-sync helpers tied to the build/release workflow |
| `debug/` | Manual incident-response tools — non-routine, never substitute for `verify/` |
| `privileged/` | High-authority maintenance that mutates core state; requires `ELEFANTE_PRIVILEGED=1` for writes |
| `demo/` | Showcase, benchmark, onboarding seeds — never operational tooling |

## Documentation Contract

- Every live entrypoint under `scripts/` is listed in this file with what it does and when to use it.
- A script with no documented question is a leak. Either give it a question or delete it **with a recorded reason in `CHANGELOG.md` under `### Removed`**.
- Add, move, or delete a script → update this file in the same commit.

---

## `scripts/setup/` — Bootstrap

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `install.py` | Single-entry installer: venv, dependencies, empty DB/schema initialization, strict isolated project registration, required Codex connection, optional non-blocking compatibility previews, disposable installed-Recall acceptance, verified managed baseline backup, and private acceptance receipt. | First-time install, repair, or clean reinstall. |
| `bootstrap_release_bundle.py` | Stable-path wrapper that places a downloadable installer payload at `~/.elefante/app/current`, carries one or more selected project folders into `install.py`, and independently verifies the first-run receipt. | Running a downloadable bundle outside a source checkout. |
| `managed_python.py` | Provides a private Python 3.12 when the computer has no Python 3.11–3.13. Downloads a pinned `uv` release, refuses to run it unless its SHA-256 matches the value pinned in the file, then installs Python into `~/.elefante/runtime-python`. Standard library only. | Called by `install.sh` when no supported Python is found; also runnable by hand to test. |
| `managed_python.ps1` | Windows twin of `managed_python.py` (PowerShell, which ships with Windows). Same pinned checksums, same private folder under `%USERPROFILE%\.elefante\runtime-python`. A test fails if its hashes differ from `managed_python.py`. | Called by `Install Elefante.bat` when no supported Python is found. |
| `configure_vscode_bob.py` | Adds the Elefante bridge entry to VS Code's Copilot-harness file `~/.copilot/mcp-config.json` and to IBM Bob configuration. It removes an entry an earlier release wrote to the deprecated `mcp.json`, refreshes only installer-owned entries, and preserves user configuration. | Initial VS Code/Bob setup or after moving the repo. |
| `configure_antigravity.py` | Adds the Elefante bridge entry to `~/.gemini/config/mcp_config.json`, the global file shared by the Antigravity App, IDE, and CLI, and removes an entry an earlier release wrote to `~/.gemini/antigravity/mcp_config.json`. | Initial Antigravity setup or after moving the repo. |
| `configure_cursor_kiro.py` | Detects Cursor, Kiro, Gemini CLI, Cline, and Pi user directories, then adds their Elefante bridge entries without touching absent hosts. | Initial Cursor/Kiro/Gemini/Cline/Pi setup or after moving the repo. |
| `configure_cli_agents.py` | Uses the native Claude Code, Codex, OpenClaw, Hermes, and Grok CLIs to register the bridge and fingerprint host-owned state. For Codex it installs one marked Recall-routing block in the active guidance path, preserves user text, and rolls back only its new or prior owned registration if guidance fails. | Initial Claude Code/Codex setup or after moving the repo. |
| `configure_additional_hosts.py` | Detects Zed, Continue, and DeepSeek Harness, writes only Zed's exact `context_servers.elefante` JSON entry or Continue's dedicated MCP block, delegates DeepSeek Harness to `configure_deepseek_harness.py`, and fingerprints emitted state for safe uninstall. | Initial Zed/Continue/DeepSeek Harness setup or after moving the runtime; use `--host` to constrain the detected adapter. |
| `configure_deepseek_harness.py` | Appends one marked MCP-manager `insert` row launching the authenticated `src.mcp.stdio_bridge` to the `cordis.patch.yml` of each existing DeepSeek Harness `desktop` or `web` profile (`$DSH_HOME`, else `~/.dsh`); migrates an unchanged legacy unauthenticated HTTP block and preserves user-edited blocks. No token is stored in the profile. Never creates a profile or file; refuses CRLF, empty, comment-only, non-list, or unvalidated files; validates with the app venv's PyYAML. | Initial DeepSeek Harness setup, upgrade from a pre-auth raw HTTP block, or after moving the runtime. Restart DeepSeek Harness afterwards. |
| `host_selection.py` | Defines the canonical installer host IDs, labels, and adapter-family routing shared by CLI and native installer flows. | Imported by installer entrypoints; not run directly. |
| `install_manifest.py` | Internal helper that atomically tracks whole files, owned JSON entries, commands, and marked text blocks emitted by Elefante installers. Uninstall removes only unchanged owned material. | Imported by setup emitters; not run directly. |
| `init_databases.py` | Initializes the configured SQLite vector store and Kuzu schema without adding demo or acceptance memories. | After a durable-store reset. |

## `scripts/verify/` — Proofs

See the Installation Verification Ladder above for steps 1–3. Other verifiers:

| Script | Proves | When to use it |
| ------ | ------ | -------------- |
| `verify_scoring_sandbox.py` | All 5 retrieval signals + dashboard taxonomy on a 100-memory sandbox; auto-cleanup. | Changes to `retrieval.py`, co-activation, temporal scoring, or dashboard serialization. |
| `verify_dashboard_health.py` | HTTP reachability and JSON shape of running dashboard endpoints. | After starting the dashboard, or when the UI is blank. |
| `verify_dashboard_snapshot.py` | Structural integrity of `dashboard_snapshot.json`. | After `update_dashboard_data.py`, before the frontend consumes it. |
| `verify_emoji_policy.py` | Strict surfaces have no emojis. | After LLM-generated content lands; pre-commit hygiene. |

## `scripts/lifecycle/` — Server & Data Control

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `restart_elefante.py` | Process-level restart with stale-lock cleanup and optional process-authored PID/version verification. | After `src/` changes that the live server needs to pick up. |
| `backup_elefante_data.py` | Checksum-manifested zip backup engine used by Recover and package transactions; excludes nested recovery archives. Its explicit path options are operator/developer controls, not a customer setup choice. | **Stop Elefante before direct operator use.** Normal customers use Recover's managed directory. |
| `restore_elefante_data.py` | Dry-run-first checksum-verified restore engine used by Recover and package transactions; existing data is moved aside by default. Its explicit archive path is an operator/developer recovery control. | Normal customers select a managed archive in Recover. Direct operator use requires a stopped runtime, preflight, then `--apply`. |
| `reset_factory.py` | Privileged, dry-run-first reset that moves configured/default vector and Kuzu stores into a timestamped recovery area. | Last resort or explicit privacy wipe. Never for Kuzu-only or lock-only issues. It refuses a configuration that would contain its own recovery directory. |
| `backfill_memory_provenance.py` | Adds explicit `legacy` provenance to memories created before the daemon. Dry-run by default; `--apply` persists. | After reviewing migration candidates, before treating provenance as complete. |
| `migrate_chroma_to_sqlite.py` | Copies ChromaDB to an isolated snapshot, stages SQLite, and verifies UUID/metadata/embedding/search parity. Dry-run uses temporary storage; `--apply` requires an exact verified backup and `STOPPED` confirmation, leaves Chroma and configuration unchanged, and reserves a new destination without replacing any existing path. | Before replacing ChromaDB because of GAP-029; run dry-run first, then inspect its JSON proof before authorizing apply. |
| `daemon_service.py` | Renders and manages a launchd, systemd-user, or Task Scheduler user daemon. Dry-run by default; `--apply` writes or removes only Elefante's unchanged service definition. | Install, inspect, or remove the shared local daemon service. |
| `doctor.py` | Read-only report of runtime health, installer ownership, configured surfaces, host coverage, and installed provenance. Customer readiness requires at least one verified agent connection, active installer-owned Recall guidance when Codex is connected, and live Recall capability with safe annotations and a bounded read-only status; `--json` never exposes host commands, values, or recalled context. | Diagnose readiness before connecting another host or after an upgrade, repair, or rollback. |
| `uninstall_elefante.py` | Ownership-safe detachment engine used by the exact official-package uninstall. Dry-run by default; it removes only unchanged Elefante-owned service/host surfaces, preserves modified customer configuration, and leaves app/data removal to the outer verified package transaction. | Detach Elefante-owned integrations without claiming ownership of customer edits. |

## `scripts/pipeline/` — Extracts & Snapshots

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `update_dashboard_data.py` | Reads the configured embedded vector store plus Kuzu and emits `dashboard_snapshot.json`; legacy Chroma remains readable when explicitly configured. | After bulk memory changes, or when the dashboard shows stale counts. Follow with `verify_dashboard_snapshot.py`. |
| `export_memories.py` | Read-only JSON/CSV corpus export from the configured embedded vector store. `--format json\|csv\|all`; JSON is a portable memory-migration source, while CSV remains analysis-only. Neither is a full backup. | Before a surgical delete (before/after diff), offline analysis, or a portable JSON migration. |
| `import_memories.py` | Validates an export, detects ID collisions, regenerates embeddings with the configured local model, and performs additive writes only after an explicit `--apply --confirm-stopped STOPPED`; non-empty targets require a verified binary backup. Graph topology is not restored. | Preview a JSON migration first; stop the runtime, then apply with `--confirm-stopped STOPPED` and a verified backup when the target already contains data. |
| `session_intelligence.py` | Explicit consent, provider/estimated usage and outcome ingest, versioned rate cards, Signal Cards, aggregate training hypotheses, metadata export, retention, deletion, and safe dashboard snapshot refresh for the separate local Session Intelligence ledger. | Use only after choosing exact purposes; the feature is off by default and raw prompts/transcripts are never valid input. |
| `team_sync.py` | Creates, verifies, dry-runs, and imports signed exact-scope Team Sync bundles through a secure owner-only HMAC key file. Imports are additive, regenerate local embeddings, withhold conflicts, and require exact scope/STOPPED/verified-backup gates before a non-empty target is changed. It is an explicit operator transfer and does not enable shared or cross-project Recall. | Advanced operator use only; share an explicit memory-ID allowlist through a user-chosen local transport and never pass the HMAC key as a CLI value. |

## `scripts/ci/` — Build & Release

Release flow: `advise_version_bump.py` → write CHANGELOG → `bump_version.py X.Y.Z` → `bump_version.py --check` → commit.

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `advise_version_bump.py` | Classifies staged diff as MAJOR/MINOR/PATCH. | Before writing the CHANGELOG entry. |
| `bump_version.py` | Cascades the chosen version across runtime/package declarations. Published-release claims remain pinned until publication is verified. | After writing the CHANGELOG. Run `--check` after. |
| `build_installer_bundle.py` | Builds the full developer/diagnostic installer bundle, including repository support material and an explicit `development` build identity. | Developer validation only; never use this archive as a customer release asset. |
| `build_release_client.py` | Builds the macOS, Windows, or Linux customer installer from a strict runtime allowlist and binds the payload to its version, clean source commit, and candidate/release channel. | This is the sole builder for customer candidates and tagged release installers. |
| `prepare_windows_branding.py` | Wraps the canonical Elefante PNG pixels in a Windows ICO container and emits a semantic-version-bound PyInstaller version resource. | On a Windows build runner before `build_windows_installer.py`; it never redraws the brand asset. |
| `build_windows_installer.py` | Builds a branded one-file Windows EXE wrapper around the maintained customer ZIP, validates PE structure, and requires verified Authenticode for candidate/release publication classes. | Windows CI after the customer ZIP passes its maintained verifier; unsigned output is local validation only. |
| `resolve_release_publication.py` | Returns `release` only when the Git ref is the exact `v<source-version>` tag; branch, pull-request, and manual builds remain candidates. | Before building any customer artifact in the tagged-release workflow. |
| `verify_release_client.py` | Rejects a customer installer with developer leakage, unexpected files, broken launchers, misleading timestamps, invalid publication metadata, dirty/unidentified source, or disagreement between archive and installed-payload identity. | Immediately after every customer installer build and before artifact upload. |
| `run_product_release_scenarios.py` | Produces private, content-free, exact-artifact receipts for product Scenarios A–F. A/B/C/F first install the supplied package into separate new disposable roots; D runs interruption and a real post-switch failed-update rollback alone with a distinct baseline package; E runs backup, restore, uninstall, and reinstall alone under one disposable root. | Only on a dedicated clean macOS Apple Silicon + Codex acceptance machine. Run `--help`; never point it at customer data or a normal Elefante installation. |
| `verify_product_release_gate.py` | Fails closed unless it can read the exact DMG, pass live macOS signature/Gatekeeper/notarization checks, bind all six private scenario receipts, verify seven distinct native/accessibility evidence files, and bind three unfamiliar-user Scenario A receipts to real first-run receipts with declared zero founder intervention. It creates none of that evidence and cannot machine-prove that a participant is unfamiliar. | After the exact-package scenario runners and human trials produce their receipts; before any product-release approval. It is not yet wired into tagged publication. |
| `verify_task_intelligence_benchmark.py` | Verifies the current 32-task diagnostic benchmark, calibration/holdout isolation, executable acceptance nodes, answer leakage, and behavioral acceptance/rollback readiness. | Before any Task Intelligence run; add `--require-promotion-ready` for a fail-closed promotion check. |
| `audit_task_intelligence_retrieval.py` | Measures whether v2 pre-fix retrieval reaches historical repair files without using future content for selection. Diagnostic only; it cannot prove task improvement. | After changing v2 chunking or candidate ranking, on calibration only. |
| `run_task_intelligence_baseline.py` | Runs isolated no-Brief calibration trials from one-commit historical snapshots; requires exact run counts and cumulative total/uncached token caps; separates outcomes by model configuration and stores metadata only. | Establish or resume the calibration baseline after the benchmark verifier passes. |
| `run_task_intelligence_evaluation.py` | Runs seeded paired no-Brief/Task-Brief or source-only/memory-component trials with identical reasoning rules, v1/v2 profile isolation, source-grounded local retrieval, deterministic sealed-fixture preflight, exact caps, contract-bound schema-v3 outcomes, failure-workspace preservation, and no raw transcripts. | Calibration only until a behavioral manifest is promotion-ready; inspect every preserved failure before another run and keep v1 as rollback. |
| `summarize_task_intelligence_evaluation.py` | Pairs profile- and task-contract-isolated outcomes, reports complete-pair acceptance efficiency plus all observed input-and-output token spend, applies clustered 95% confidence and resource limits, and blocks cheap failures, acceptance regressions, stale evidence, or diagnostic-only evidence from promotion. | After paired runs; promotion additionally requires a verified behavioral manifest. |
| `build_dmg.py` | Builds the branded macOS DMG. Uses Swift to compile `installer_app.swift` into `Install Elefante.app` when available; otherwise falls back to `installer_gui.py`. `--sign` for notarized releases. | In CI on a macOS runner after `build_release_client.py`. |
| `installer_app.swift` | Native AppKit installer surface requiring detected Codex, exposing other detected hosts only as optional compatibility previews, displaying the managed backup location, and requiring project-folder selection on a fresh install. | Compiled by `build_dmg.py`; not run directly. |
| `installer_gui.py` | Portable Tk fallback with the same fresh-install project-selection contract when Swift is unavailable. | Not run directly in the preferred path. |
| `render_release_notes.py` | Renders GitHub release body from the matching `CHANGELOG.md` entry. | In CI before publishing a tagged release. |
| `select_release_assets.py` | Filters artifacts against GitHub's per-file upload cap; emits workflow outputs. | In CI before `action-gh-release`. |
| `generate_release_checksums.py` | Generates or verifies a deterministic, basename-sorted `SHA256SUMS` manifest for an exact set of release assets. | On each build runner for archive integrity smoke tests, then in the release job before publishing assets. |
| `list_mcp_tools.py` | Reads `server.py` and prints the live MCP tool + prompt inventory. | After modifying `server.py` to verify `docs/reference/tools.md` is in sync. |
| `bundle_docker_package.sh` | Tarball of the Docker bundle for environments without full repo access. | Distribution packaging. |

## `scripts/debug/` — Incident Response

Reach for these only when a compendium points here. They are not routine.

`elefante-Memory(action="search", list_all=true)` is the routine inventory tool — these scripts exist only for the cases below.

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `manage_lock.py` | Inspect and optionally remove the Elefante write lock; `--kill` to stop the MCP process first. | Write operations hang or `lock held` errors. Always dry-run first. |
| `reset_kuzu_nuclear.py` | Backup-and-remove the exact configured Kuzu graph path; rejects broad targets and requires exact confirmation for external storage. | Kuzu corrupted but vector memory must be preserved. |

Lock guidance: default = inspect only; `ELEFANTE_PRIVILEGED=1 manage_lock.py --apply --confirm DELETE` removes the lock; add `--kill` when the server is unresponsive.

## `scripts/privileged/` — Deep Overrides

Mutations require `ELEFANTE_PRIVILEGED=1`. Always `backup_elefante_data.py` first.

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `delete_memories_surgical.py` | Risk-scored deletion across the configured vector store + Kuzu with impact report and JSON export. Default dry-run. | Low-value memories degrading dashboard clarity. Backup → `--auto` dry-run → targeted `--apply`. |
| `inspect_memory_graph.py` | Read-only semantic/temporal review of memory IDs or backup JSONs. No external embedding calls. | Before passing IDs to `delete_memories_surgical.py`. Audit backup JSONs after a deletion run. |

## `demo/` — Showcases

| Script | What it does | When to use it |
| ------ | ------------ | -------------- |
| `generate_showcase_snapshot.py` | Writes a deterministic, source-grounded 37-memory dashboard snapshot with clearly declared synthetic behavioral metadata; never opens a durable store. | For product demos, screenshots, and UI acceptance without exposing or mutating user memory. |
| `generate_100_memories.py` | Legacy Chroma + Kuzu behavioral-store benchmark. It mutates only the explicit isolated `--db` path and requires `--force` to replace one. | Only when exercising historical 100-memory store behavior; not for the current dashboard showcase. |
| `benchmark_sqlite_vector_store.py` | Creates a deterministic, disposable SQLite store and reports exact-cosine retrieval latency as JSON. It never opens existing ChromaDB or Elefante data. | Before approving a SQLite default/migration performance envelope; use `--max-p95-ms` to enforce a measured threshold. |
