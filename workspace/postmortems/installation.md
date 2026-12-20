# Installation Postmortems

> **Domain:** Installation, setup, environment, CI/release pipeline.
> **Cross-refs:** BUG/GAP rows + verification commands live in [`../ISSUES.md`](../ISSUES.md). Reusable cross-bug rules live in [`../lessons.md`](../lessons.md).
> **Format per entry:** Trigger / Root cause / Solution / Lesson. Full narrative preserved verbatim in [`_archive/installation-full.md`](_archive/installation-full.md).

---

<a id="issue-1"></a>

## Issue #1: Kuzu 0.11.x Path Breaking Change [FIXED]

**Trigger:** Fresh install fails with `RuntimeError: Database path cannot be a directory`.
**Root cause:** Kuzu 0.11.x stopped tolerating a pre-existing `kuzu_db/` directory; older Kuzu was permissive. `src/utils/config.py` eagerly called `KUZU_DIR.mkdir(exist_ok=True)` on import, breaking the new contract.
**Solution:** Removed the eager `KUZU_DIR.mkdir` from `config.py`; `src/core/graph_store.py::_ensure_database_path` now removes any pre-existing directory before letting Kuzu create its own structure; `scripts/setup/install.py` adds a pre-flight check.
**Lesson:** Read library changelogs before upgrading. Let libraries manage their own resources — eager directory creation is helpful only until it isn't.

<a id="issue-2"></a>

## Issue #2: Missing Dependencies After Clone [DOCUMENTED]

**Trigger:** Fresh clone fails with `ModuleNotFoundError: No module named 'chromadb' / 'kuzu'`.
**Root cause:** User skipped `pip install -r requirements.txt`. The error message does not name the fix.
**Solution:** `install.sh` / `install.bat` / `scripts/setup/install.py` run pip install automatically — never assume the user did.
**Lesson:** A user-facing installer must run dependency installation itself. Don't expect README compliance.

<a id="issue-3"></a>

## Issue #3: Python Version Mismatch [DOCUMENTED]

**Trigger:** Install fails with `ERROR: Package 'kuzu' requires a different Python: 3.9.7 not in '>=3.11'` or cryptic syntax errors from walrus / union types.
**Root cause:** Elefante requires Python 3.11–3.13; older or newer interpreters are outside the installer contract. Multiple Python versions on a system can mask the selected executable.
**Solution:** `scripts/setup/install.py` checks the exact supported range and creates the virtual environment with the compatible interpreter selected by the launcher. README documents the same range.
**Lesson:** Specify Python version in requirements *and* fail fast in the installer. Cryptic syntax errors waste user time.

<a id="issue-4"></a>

## Issue #4: Config Pre-creating Directories [FIXED]

**Trigger:** Same surface as Issue #1 — Kuzu init fails on first run.
**Root cause:** `src/utils/config.py` ran `mkdir(exist_ok=True)` on import for `DATA_DIR` / `CHROMA_DIR` / `KUZU_DIR`. Worked with old Kuzu; broke 0.11.x.
**Solution:** Lazy directory creation via `ensure_data_dirs()` called by code paths that need them. `KUZU_DIR` is never created by Elefante — Kuzu owns it.
**Lesson:** Don't be helpful with directories libraries own. Eager-import side effects are landmines.

<a id="issue-5"></a>

## Issue #5: Broken Venv Escape (Trapped Agent) [FIXED]

**Trigger:** Agent runs in VS Code with corrupted `.venv`; `python scripts/setup/install.py` fails with ImportError / wrong-Python because the workspace interpreter is broken.
**Root cause:** Circular dependency — the agent's Python execution uses the broken `.venv` and cannot fix itself from within. No escape hatch to system Python.
**Solution:** Documented escape pattern: `subprocess.run(["/opt/homebrew/bin/python3.11", "-c", "..."])` with absolute path to system Python; alternative `#!/usr/bin/env python3.11` shebang in install scripts forces OS-level resolution.
**Lesson:** When the agent's interpreter is the broken thing, an absolute system-Python subprocess is the only escape. Don't assume the workspace Python is healthy.

<a id="issue-6"></a>

## Issue #6: IDE Holding Stale MCP Server Connections [DOCUMENTED]

**Trigger:** After re-install or update, IDE keeps talking to an old MCP server version (e.g. v1.6.3 when v2.1.4 is installed).
**Root cause:** IDEs (VS Code, Cursor, Antigravity) launch the MCP server as a background process at session start. Updating `mcp_config.json` does not terminate the running instance.
**Solution:** Mandatory IDE window reload after install or config change (Command Palette → Developer: Reload Window). Manual `pkill` of the zombie Python process if reload fails.
**Lesson:** IDEs do not hot-reload MCP server configurations. Make the reload step explicit in install output.

<a id="issue-7"></a>

## Issue #7: IBM Bob Non-Standard MCP Settings Path [DOCUMENTED]

**Trigger:** Auto-config script reports "Configured VS Code successfully" but IBM Bob still shows no Elefante MCP server.
**Root cause:** IBM Bob stores MCP settings at `~/.bob/settings/mcp_settings.json` (non-standard) — not the AppData/`%APPDATA%\Bob-IDE\...` path other IDEs use.
**Solution:** `scripts/setup/configure_vscode_bob.py` checks both paths; manual fallback documented in [`../../docs/how-to/configure-ide.md`](../../docs/how-to/configure-ide.md).
**Lesson:** IDE config paths are not standardized. Always grep the IDE's own dotfile dir first; never assume the AppData convention.

<a id="issue-8"></a>

## Issue #8: CI Binary Build — Frontend Step Missing + Wrong Vite Output [FIXED v2.5.4]

**Trigger:** First `v*` tag push triggers `build-binaries.yml` and all three platform jobs fail with PyInstaller path-not-found on the `datas` entry.
**Root cause:** Two layers — (1) `elefante.spec` referenced `src/dashboard/ui/build` but Vite's `vite.config.ts` outputs to `dist/`. (2) `src/dashboard/ui/dist/` is gitignored so CI checks out without it; no `setup-node` + `npm ci && npm run build` step preceded PyInstaller.
**Solution:** `elefante.spec` `datas` entry → `src/dashboard/ui/dist`. `build-binaries.yml` adds `setup-node@v4` + `npm ci` + `npm run build` in `src/dashboard/ui/` before the Python install step.
**Lesson:** A CI pipeline that builds compiled artifacts must include every build step required to produce them. Gitignored build outputs do not exist in CI. Verify `outDir` against `vite.config.ts` / `webpack.config.js` before referencing in a build spec.

<a id="issue-9"></a>

## Issue #9: GitHub Release Publish Failure After Successful Builds [FIXED v2.7.1]

**Trigger:** All three platform builds succeed, but `Create GitHub Release` job fails. Release object exists with macOS + Windows assets; Linux asset missing.
**Root cause:** `softprops/action-gh-release@v1` rejects assets ≥ GitHub's 2 GiB per-file release cap. Linux artifact for `v2.6.0` was 4,021,041,080 bytes.
**Solution:** `scripts/ci/select_release_assets.py` runs between artifact download and release publish, filters assets above the cap, and writes uploaded vs skipped to step summary. Workflow keeps green when smaller assets are valid; oversized asset is reported, not poisonous.
**Lesson:** Build-job success does not imply release-asset eligibility. Enforce platform upload quotas before publication or one oversized asset poisons the entire release job.

<a id="issue-10"></a>

## Issue #10: DMG GUI Installer .app Broken — Multi-Edit Corruption [FIXED v2.8.1]

**Trigger:** `Install Elefante.app` exits code 1; no GUI window. `IndentationError: unexpected indent` on `installer_gui.py:173`.
**Root cause:** `scripts/ci/installer_gui.py` was patched 3+ times in a single session via overlapping string-replacement edits (chmod fix, dark→light palette swap, path display additions). Result: undefined `style`, orphaned kwargs, duplicate widget constructors, references to nonexistent palette keys. File was never committed — no git recovery possible.
**Solution:** Rewrote the corrupted zone (~140 lines: `__init__` tail + `_build_ui`) from scratch as a coherent light-mode version. Verified by `py_compile`, AST structural check, DMG rebuild + diff, `.app` launch, full pytest.
**Lesson:** After any multi-edit session on a single file, run `py_compile` BEFORE moving on. Test suite passing means nothing if the test suite doesn't import the file. Commit working states; don't leave critical files untracked across sessions.

<a id="issue-11"></a>

## Issue #11: DMG Customer Surface Broken — Tk/Aqua Paint Failure [FIXED v2.9.0]

**Trigger:** `.app` launches successfully, `GUI_RUNNING=YES`, widgets exist with valid geometry — but the rendered window is a mostly blank white screen with no usable installer experience.
**Root cause:** Three-layer chain. (a) BUG-019's syntax rewrite used `tk.Label(parent, bg=C["panel"], ...)` everywhere. (b) On macOS, the Aqua theme overrides explicit `bg=` on `tk.Label` — backgrounds are OS-painted. (c) Result: invisible text against white window. `py_compile`, launch liveness, and widget-tree dump all passed; only a screenshot caught it.
**Solution:** Pivoted DMG `.app` away from Tk for the customer surface. `scripts/ci/installer_app.swift` (native AppKit, 794 lines) is now the primary installer; `installer_gui.py` retained only as fallback when Swift compilation is unavailable. Both surfaces route failures to the same persisted `.elefante-install-{summary,status,log}` files.

### Question-First Verification Path

For installer UX bugs, **start with the narrowest customer-visible question** and only widen proof when the prior check fails:

1. Screenshot the rendered installer surface (customer-visible proof).
2. Only if the screenshot is still broken, inspect widget existence separately (`winfo_children`, geometry).
3. Treat compile/launch/widget-tree gates as secondary diagnostics, not authoritative.

This is the **quality-per-token path for installer UX bugs**: customer-visible proof first, internal diagnostics second.

**Lesson:** A live widget tree is not proof of a usable UI. Customer-facing desktop UI must be verified as pixels (screenshot), not as process state.

<a id="issue-12"></a>

## Issue #12: Installer Seed-Memory Collision With Test-Memory Guard [FIXED v2.9.1]

**Trigger:** Every fresh install fails at stage 3 (Database Initialization). `.elefante-install.log` shows `blocked_test_memory_submission` with `Matched conditions: tag 'test' present`.
**Root cause:** Two correct surfaces collided. (a) Guard from BUG-011 in `src/core/orchestrator.py::add_memory()` rejects any submission with tag `"test"`. (b) `scripts/setup/init_databases.py::inject_seed_memory` submitted `tags=["seed", "test", "passcode"]` — legacy phrasing from the README's "test passcode" wording. The seed is a *production* memory (proves MCP handshake on first query); the `"test"` tag was wrong.
**Solution:** One-line change to seed payload: `tags=["seed", "passcode"]`. Content-search by "Indigo-Echo" still works.
**Lesson:** Guards that protect a data surface must be tested on *both* positive AND negative paths at the exact call sites that use them. Two individually-correct surfaces with intersecting value spaces ship a broken interaction. The installer should propagate the underlying rejection reason into the summary, not surface a generic "stage failed."

<a id="issue-13"></a>

## Issue #13: Installer Reuse Mode Fails When `pip` Missing From .venv [FIXED]

**Trigger:** `.venv` has working Python 3.11 but install Step 2 fails with `No module named pip` and `Pip self-upgrade failed`.
**Root cause:** Reuse path validated only that `.venv/bin/python` existed. A `uv venv --python 3.11`-created environment is valid Python but pip-less. `install_dependencies()` called `python -m pip ...` without verifying pip first.
**Solution:** `scripts/setup/install.py::install_dependencies()` runs `python -m pip --version` before any dependency step; on failure, runs `python -m ensurepip --upgrade` and rechecks. Failure cites this entry directly.
**Lesson:** A reusable virtual environment must be validated at the *tool* level, not just the interpreter level. `python` exists ≠ `pip` exists.

<a id="issue-14"></a>

## Issue #14: Installer Bundle Build Walks `.venv*` Backups [FIXED]

**Trigger:** `scripts/ci/build_installer_bundle.py` fails with `FileNotFoundError: '.venv.broken.<timestamp>/bin/python3'` after a workspace recovery left backup venvs in place.
**Root cause:** Bundle exclusion list contained exact `.venv` only. Broken-symlink backup directories like `.venv.broken.20260417-132309/` slipped through `should_exclude()` and crashed `zipfile.ZipInfo.from_file()`.
**Solution:** Top-level exclusion now uses prefix match: `TOP_LEVEL_PREFIX_EXCLUDED = (".venv",)`. Anything starting with `.venv` is excluded. Failure message cites this entry.
**Lesson:** Repo packagers must exclude *families* of local env directories, not the primary name. When a build step fails on workspace state, the failure should name the recovery doc, not dump a raw traceback.

---

<a id="issue-15"></a>

## Issue #15: Test Manifest Leakage [BUG-032, FIXED, guarded]

**Trigger:** Pre-migration inspection found `~/.elefante/install-manifest.json` containing only temporary `pytest-of-*` VS Code paths.
**Root cause:** The low-level VS Code adapter accepted `manifest_home=None`; one direct test passed a temporary target but omitted the ownership root, so `Path.home()` received test records.
**Solution:** Make `manifest_home` mandatory at the low-level helper boundary. The production caller passes `Path.home()` explicitly and every direct test supplies an isolated home. Quarantine the residual manifest before migration.
**Guard:** `pytest tests/test_install_setup.py -k "manifest_home or transport_only_bridge" -v`.
**Lesson:** A helper that writes ownership state must receive its state root explicitly. A temporary artifact path does not imply an isolated metadata path.

<a id="issue-16"></a>

## Issue #16: Lock Freshness Check Floated Transitive Dependencies [BUG-035, FIXED, guarded]

**Trigger:** PR #7's Python Quality job failed at `cmp requirements.lock ...` although the dashboard change did not modify Python requirements and the locked installation succeeded.
**Root cause:** The workflow copied only `requirements.txt` into an empty temporary directory. `uv pip compile` therefore selected newly published transitive versions instead of validating the checked-in pins.
**Solution:** Copy both `requirements.txt` and `requirements.lock` into the temporary directory before recompilation. `uv` now preserves valid transitive pins and changes the lock only when the declared requirements make that necessary.
**Guard:** `pytest tests/test_release_pipeline.py -k "lock_freshness" -v` verifies the copy → compile → compare order; a clean temporary reproduction must compare byte-for-byte.
**Lesson:** A lock-freshness gate must validate the existing lock, not ask the package index for today's preferred solution. Otherwise unrelated upstream releases make CI nondeterministic.

<a id="issue-17"></a>

## Issue #17: Release Installer Launcher And First-Run UX Failure [BUG-037, FIXED, guarded]

**Trigger:** A stakeholder clicked the macOS download and received an extracted `elefante-installer-macOS` directory containing both `install.sh` and `install.bat`, with no obvious next action. Cross-platform asset inspection then found the published v2.11.1 Windows launcher contained ASCII backspace byte `0x08` in `scripts\setup\bootstrap_release_bundle.py`.
**Root cause:** The bundle generator treated archive structure as the acceptance contract. It emitted both OS wrappers into every platform bundle, gave users implementation filenames instead of a primary action, and embedded a Windows path in a normal Python triple-quoted string, so `\b` was decoded before ZIP creation. Existing tests asserted filenames only; they never decoded launchers, rejected control bytes, or exercised the customer entrypoint.
**Solution:** Emit platform-specific root launchers, add `START HERE.txt`, give macOS a double-clickable `Install Elefante.command`, give Windows a legible `Install Elefante.bat`, preserve Unix execute bits with explicit ZIP metadata, emit Windows CRLF, and use a raw string for the bootstrap path. Regression coverage reads the launcher bytes, rejects hidden control characters, checks exact entrypoints, and dry-runs the macOS customer launcher.
**Guard:** `pytest tests/test_installer_bundle.py -v`; build `macOS`, `Windows`, and `Linux` bundles; inspect archive root entries; execute `Install Elefante.command ... --dry-run` from a fresh extraction.
**Boundary:** The three published v2.11.1 installer assets were replaced under explicit storefront remediation authority on 2026-07-29. Their re-downloaded SHA-256 digests match the validated local archives; the macOS and Windows files remain launcher ZIPs, not signed native packages.
**Lesson:** A release ZIP is a customer interface. Verification must decode and execute the exact downloaded entrypoint, not merely prove that an archive contains files with plausible names.

<a id="issue-18"></a>

## Issue #18: Installer Dry-Run Mutated The Live Installation [BUG-038, FIXED, guarded]

**Trigger:** Destination validation executed the downloaded macOS and Linux launchers with `--dry-run`. Both invocations moved the live `~/.elefante/app/current` installation to backups and placed the v2.11.1 payload before printing the delegated command.
**Root cause:** `bootstrap_release_bundle.py` called `place_payload()` before its `if args.dry_run` branch. The flag suppressed only the delegated installer process, not the bootstrap mutation, so the command name promised a stronger invariant than the control flow implemented.
**Solution:** Build the delegated command first and return immediately for `--dry-run`; payload placement, backup creation, and subprocess execution now occur only after that branch. The original v2.9.2 installation was restored from the first backup, and validation payloads were quarantined without deletion.
**Guard:** `pytest tests/test_installer_bundle.py -k "dry_run" -v` monkeypatches `place_payload` to fail if called and asserts an absent target stays absent. Artifact smoke uses an isolated `--install-root` and independently asserts it was not created.
**Lesson:** A dry-run flag is a no-mutation transaction boundary, not a “skip the last command” option. Test the absence of every durable side effect.

<a id="issue-19"></a>

## Issue #19: Initializer Reported Retired Chroma Path [BUG-039, FIXED, guarded]

**Trigger:** The v2.12 release audit found that fresh-install configuration selected SQLite while the database initializer still described Chroma and reported `<data>/chroma` instead of the configured vector path.
**Root cause:** The initialization script predated the backend factory and retained a hard-coded diagnostic path after SQLite became the default.
**Solution:** Initialization and verification now use `vector_store.type`, `vector_store.persist_directory`, and `graph_store.database_path` from the active configuration.
**Guard:** `pytest tests/test_install_setup.py -k "configured_storage_paths" -v`.
**Lesson:** Backend selection and operator diagnostics must read the same configuration contract; a correct factory with stale initialization messages is still a broken install experience.

<a id="issue-20"></a>

## Issue #20: Customer-Global Installation and Host Coverage [BUG-040, FIXED, guarded]

**Trigger:** The first customer journey found Elefante running from a developer checkout with incomplete host coverage. A later real v2.12.2 repair installed the stable runtime but preserved older Codex and VS Code registrations because they predated installer ownership metadata; its final verifier also timed out while starting a separate direct server instead of testing the bridge customer hosts use.
**Root cause:** The original hardening could refresh only manifest-owned registrations. It correctly protected user configuration but had no narrow rule for adopting genuine older Elefante entries. Separately, the handshake verifier retained the pre-daemon `src.mcp.server` path and a ten-second cold-start limit after integrations moved to `src.mcp.stdio_bridge`.
**Solution:** Release bundles pass explicit customer scope and configure every detected compatible host against one stable per-user runtime, data root, and loopback daemon. Customer repair may adopt an unowned entry only when its argument vector structurally identifies `src.mcp.server` or `src.mcp.stdio_bridge`; a shared name or path text is insufficient, and the prior Codex command is reconstructed for rollback. The final handshake now exercises the installed stdio bridge and daemon with a cold-start-safe timeout. Runtime identity, exact registrations, and customer readiness remain manifest-verified and fail closed.
**Guard:** `pytest tests/test_installer_bundle.py tests/test_install_setup.py tests/test_installer_gui.py tests/test_mcp_handshake_verifier.py -q` covers release scope, stable host planning, safe legacy adoption, foreign same-name preservation, rollback, runtime identity, bridge selection, uncovered-host diagnostics, and the global macOS host surface. Live proof on 2026-08-05 completed a v2.12.2 repair with Codex, VS Code/Copilot, and Antigravity verified; `doctor --json` returned `customer_ready: true`; daemon health and the real bridge handshake passed.
**Lesson:** “Global” is a verifiable customer invariant, not an install-path adjective. Upgrade safety needs both precise ownership and a narrow adoption path for known older product registrations, and readiness must test the transport customers actually run.

<a id="issue-21"></a>

## Issue #21: Customer Installer Leaked Developer Repository Material [BUG-041, FIXED v2.12.2, guarded]

**Trigger:** A first-customer macOS installation of the public v2.12 archive exposed the repository workspace, tests, migration and developer-only utilities, internal instructions, and the full development lock. The installed environment also carried test and lint packages that a customer never needs.
**Root cause:** `build_installer_bundle.py` recursively copied nearly the whole repository, with only broad exclusion rules. Its installer always consumed `requirements.lock`, which combines runtime and development dependencies. The archive had a customer launcher but did not have a customer payload boundary.
**Solution:** Release Client Candidate 1.0 has its own `requirements.client.txt` and hash-locked `requirements.client.lock`. Its cross-platform customer builder copies only explicit runtime source, installer/health scripts, prebuilt dashboard assets, and customer files. Its manifest selects the `client` installer profile, so `install.py` uses the runtime lock and skips repository-only agent-bootstrap validation. A separate verifier rejects unexpected archive paths, developer directories, development dependencies, invalid launchers, misleading timestamps, and invalid client metadata. The tagged-release workflow uses this builder on macOS, Windows, and Linux. The full developer installer remains available for diagnostics but cannot be published as the customer asset.
**Guard:** `./.venv/bin/python -m pytest tests/test_release_client_bundle.py tests/test_installer_bundle.py tests/test_install_setup.py -q`; generate the dashboard; run `./.venv/bin/python scripts/ci/build_release_client.py --output <zip>` then `./.venv/bin/python scripts/ci/verify_release_client.py --archive <zip>`; CI re-compiles and audits the client lock, builds/verifies the archive, performs a real fresh macOS install through the exact Finder launcher, requires customer-ready `doctor` output, and proves safe daemon/runtime unregistration.
**Boundary:** The customer-only artifact is the published v2.12.2 distribution. Development checkouts and their wider dependency/tooling surface remain separate.
**Lesson:** A friendly launcher cannot make a repository snapshot into a customer product. The customer artifact must be allowlisted, profile-specific, and rejected automatically when any development surface leaks in.

<a id="issue-22"></a>

## Issue #22: Clean-Machine Installer Imported Product Dependencies Before Setup [BUG-042, FIXED v2.12.2, guarded]

**Trigger:** The exact customer launcher on a fresh macOS runner placed the v2.12.2 payload, then crashed immediately with `ModuleNotFoundError: No module named 'pydantic'`.
**Root cause:** `install.py` imported `src.__version__` at process startup. Importing `src` also imported Elefante models and `pydantic`, but the installer's dependency stage had not yet created the virtual environment or installed the client lock.
**Solution:** Installer startup reads the strict semantic version assignment from `src/__init__.py` with the standard library. It does not import product code until after dependencies exist.
**Guard:** `pytest tests/test_install_setup.py -k "entrypoint_starts_without_product_dependencies" -v` launches the installer help path with `python -S`, which disables site packages. The isolated macOS workflow then executes the full customer launcher and requires customer-ready `doctor` output.
**Lesson:** An installer must bootstrap using only the standard library until it has installed its own dependency contract.

<a id="issue-23"></a>

## Issue #23: Client Health Required Developer SDD Baseline [BUG-043, FIXED v2.12.2, guarded]

**Trigger:** After the clean customer install successfully created its environment, installed dependencies, initialized storage, generated the dashboard, started the daemon, and completed host detection, final health verification reported `System Baseline: UNHEALTHY`.
**Root cause:** `verify_health.py` always required Elefante's internal developer SDD directives and developer specification memories. The client runtime intentionally excludes those instructions and seeds only task-focused grounding, continuity, conflict, and secret-safety directives.
**Solution:** Health verification selects its baseline from the runtime profile. A client runtime must contain every client directive, no developer SDD directive, and does not require developer specification memories. Developer checks retain the full SDD contract.
**Guard:** `pytest tests/test_install_setup.py -k "client_health_checks_customer_baseline" -v`; the isolated macOS workflow requires the entire customer launcher and `doctor` readiness path to pass.
**Lesson:** Product health must verify the product contract for the active runtime profile, not the development environment that produced it.

<a id="issue-24"></a>

## Issue #24: Release-Candidate Workflows Embedded The Previous Version [BUG-045, FIXED, guarded]

**Trigger:** PR #26 bumped the package to v2.12.3. Both the Quality dashboard job and the standalone client-candidate job built an archive named for v2.12.2, then rejected the valid v2.12.3 manifest as a version mismatch.
**Root cause:** The builder, verifier, and candidate workflows duplicated the current product version in candidate metadata, archive paths, artifact names, extraction commands, and the installed-version assertion. The version bumper intentionally updates package declarations only, so this hidden version state drifted on the first patch release. The first repair then used `from src import __version__` in pre-dependency jobs, recurring BUG-042 because importing `src` requires `pydantic`.
**Solution:** Derive candidate metadata directly from the manifest product version. The standard-library release builder exposes `--print-version` without importing product modules. Each candidate lane resolves that value once, derives its archive path, carries it through workflow outputs, and compares the installed runtime against it. Regression coverage rejects the retired release literal and runs version discovery under `python -S`.
**Guard:** `pytest tests/test_release_client_bundle.py tests/test_release_pipeline.py -q`; both GitHub candidate lanes must build and verify the version-bumped artifact.
**Lesson:** Release automation must derive artifact identity from the package version through a pre-dependency-safe source. A release number copied into workflow paths is hidden version state; importing the product merely to read that state violates the installer bootstrap boundary.

<a id="issue-25"></a>

## Issue #25: Installed Runtime Version Did Not Identify Its Source [BUG-054, FIXED AGAIN in development]

**Trigger:** A 2026-08-13 audit compared the installed runtime with published
main and the Task Intelligence development branch. The installed
`src/mcp/server.py` blob matched unreleased commit `7c705ca`, while
`src/__init__.py` and `~/.elefante/install-manifest.json` reported `2.12.2`.
The manifest contained no source commit or release channel.
During the first exact-candidate attempt, GitHub Actions then exposed a second
boundary error: the pull-request workflow used the default temporary merge
checkout, so the archive truthfully embedded an ephemeral merge SHA rather than
the durable reviewed branch-head SHA. Installation was stopped before mutation.
**Root cause:** Runtime identity records only the semantic version, application
root, data root, and customer/developer scope. That is sufficient when every
build with a version is byte-equivalent to the release, but it cannot distinguish
published, development, or candidate code built from different commits.
The candidate workflow also assumed `GITHUB_SHA` always meant the reviewed
source commit; for a `pull_request` event it denotes GitHub's temporary merge
commit. A later Gauntlet recurrence found that the release builder, installer
builder, and installer all asked Git to ignore untracked files when declaring
the source clean. An untracked runtime module could therefore enter a payload
whose metadata claimed clean source.
**Impact:** Installed-path evidence can be attributed to the wrong release;
`doctor` can report a truthful semantic version but an incomplete build
identity; development features may appear published. This does not prove that
any external customer received the development build.
**Solution:** Customer archives now contain the source identity twice at
different boundaries: publication metadata in `installer-manifest.json` and an
installed `elefante-build.json` inside the payload. The verifier and bootstrap
require them to match before host mutation; `install.py` records version, source
commit, source cleanliness, and channel in schema-v3 ownership state; `doctor`
compares that state with the installed payload and rejects missing, legacy,
dirty, development-channel, version-mismatched, or commit-mismatched customer
identity. Developer bundles declare `development`; known-good rollback is a
normal reinstall whose older payload identity replaces the newer record.
Candidate artifact jobs now resolve one `SOURCE_COMMIT`: the pull-request head
SHA for PRs and `github.sha` for tags, pushes, and manual runs. They check out
that exact commit before building and compare the installed identity with the
same value. Candidate checksum manifests are generated from inside `dist/`, so
they remain valid after GitHub strips the upload directory. All three local
source-identity helpers include untracked files in the cleanliness decision.
**Guard:** Focused installer, release-client, doctor, and workflow tests cover
candidate/release versus development, malformed and legacy identity, archive
drift, delegated-install drift, upgrade, repair, and known-good reinstall. The
macOS candidate workflow additionally requires the installed source commit to
equal `SOURCE_COMMIT`. Workflow regressions require both candidate producers to
use the same durable checkout rule and require the standalone artifact checksum
to use a portable basename. A temporary real Git repository regression proves
that a newly added untracked runtime module makes all three helpers dirty. The
existing live installation was not replaced.
**Lesson:** A semantic version identifies a release contract, not arbitrary code
built after that release. Reproducible product evidence requires version plus
source provenance and channel.

**Exact-candidate evidence:** PR head
`b05d794078c7121c6da009d7fe6e0ded322b721f` passed the dedicated hosted-macOS
fresh install, health, and uninstall job plus the macOS, Windows, and Linux
package builds. Downloaded `SHA256SUMS` verifies without path rewriting; the
archive manifest and payload identity both report that full SHA and clean
candidate status; the Finder launcher remains executable; and a local dry run
left its target absent. The existing live runtime was not replaced.

<a id="issue-26"></a>

## Issue #26: Bridge Session Expired When The Daemon Restarted [BUG-055, FIXED LOCALLY, guarded]

**Trigger:** A live Codex task had initialized successfully through the installed
stdio bridge. After the loopback daemon was replaced, direct health and a fresh
MCP initialization succeeded, but every call from the existing task returned
HTTP 404 because it kept presenting the prior daemon's session ID.
**Root cause:** The bridge persisted the daemon-issued `mcp-session-id` for its
entire process lifetime but did not retain enough of the successful MCP
handshake to create a replacement session. Daemon sessions correctly end with
the daemon process, while host stdio processes may live longer.
**Solution:** The bridge now caches the successful initialize request and
initialized notification. Exactly when a request with an existing session gets
HTTP 404, it establishes one fresh session, replays the initialized notification,
and retries the interrupted request once. An initialize request itself is
retried without the stale header. The bridge does not retry HTTP 500 or other
unrelated failures, emits no internal recovery response on stdout, and opens no
storage.
**Guard:** Focused unit coverage proves the exact request sequence for both a
request and an `initialized` notification plus the non-404 negative path. A
slow isolated process test keeps one real bridge alive, stops and replaces its
real daemon, then proves the exact 17-tool customer inventory and a successful
seven-field `elefante-Recall` result without reconnecting the host. The existing
two-bridge/one-daemon integration proof remains green.
**Lesson:** A transport session belongs to the daemon lifetime, not the host
process lifetime. Compatibility bridges must recover boundedly from explicit
session invalidation while allowing unrelated transport and server failures to
surface unchanged.

<a id="issue-27"></a>

## Issue #27: Package Proof Lost Checks At The Home Boundary [BUG-062, FIXED LOCALLY, guarded]

**Trigger:** The official package wrote three acceptance checks, but Elefante
Home could show only one of them. The privacy projection accepted the package
receipt and its codes while silently removing the `safety_backup` and
`product_readiness` entries.
**Root cause:** The package writer and Recover reader maintained separate fixed
check-name allowlists. Tests used an empty synthetic package-check list, so they
proved privacy but not the real producer-consumer contract.
**Solution:** Add the two fixed package check names to the Recover allowlist and
generate the regression fixture through the actual package receipt writer.
Arbitrary names, free text, paths, and next actions remain excluded; interrupted
`RUNNING` receipts remain inspectable.
**Guard:** `pytest tests/test_verified_recovery.py::test_health_exposes_only_allowlisted_package_handoff_receipt tests/test_verified_recovery.py::test_support_report_preview_and_export_are_strictly_allowlisted -q`; `ruff check src/core/verified_recovery.py tests/test_verified_recovery.py`; `git diff --check`.
**Lesson:** A privacy projection must be tested with the real producer output.
An allowlisted receipt is not product proof if valid fields disappear silently.

## Issue #28: Historical MCP Canary Used An Unsequenced Handshake

**Trigger:** PR #33 passed the maintained suite but its separate historical
task-032 known-fix canary failed. The original fixture also passed six local
repetitions, so the CI failure alone did not establish a product regression.
**Harness defect:** The fixture piped initialization, the initialized notification,
and tool discovery together, then closed stdin before awaiting responses. This
violates the intended handshake order and permits startup/EOF races. The exact
discarded CI subprocess failure is unknown; do not present that inference as a
captured traceback.
**Correction:** Use the existing MCP SDK client to await initialization, await
tool discovery, and only then close the transport. Keep the 30-second bound,
real server, isolated home, setup/uninstall commands, and every product assertion.
The fixture digest and review are renewed; historical consumed outcomes are not
rescored or promoted by this harness correction.
**Guard:** All nine historical canaries must still reject their base and accept
their exact known fix. Exact-head CI remains the publication gate.
**Prevention:** Test a stateful protocol in its valid message order. A working
local run does not excuse an invalid test client or prove clean-runner behavior.

## Issue #29: CI Repeated Model Metadata Requests Until Rate-Limited

**Trigger:** The second PR #33 Python run remained in the test suite for ten
minutes. Its captured output showed repeated Hugging Face HTTP 429 responses
and exponential retries while loading the same `thenlper/gte-base` model.
**Root cause:** Real-model tests repeatedly checked remote metadata; test success
and duration depended on a shared runner's external rate limit.
**Correction:** CI loads the actual configured model once into an explicit
runner-local cache, then runs the unchanged tests and canaries offline. Download
failure remains a failure, not a skip; preload and test phases are time-bounded.
No customer runtime or model was replaced with a fixture.
The job-level cache path uses `github.workspace`; `runner.temp` is unavailable
in that expression scope. Valid YAML alone does not prove an Actions workflow
can compile. The corrected workflow passes Actionlint 1.7.12; the release
pipeline's 22 regression tests pass without changing the offline model contract.
**Guard:** `test_quality_loads_real_model_once_before_offline_tests` enforces the
single network-enabled preload before the real offline suite. Exact-head CI
must still pass; upstream model availability is not inferred from a local cache.
**Prevention:** Separate dependency acquisition from behavioral tests. A green
local cache is not permission to ignore hosted-runner network failures.

<a id="issue-30"></a>

## Issue #30: Installer Wrote Host Registrations Where Hosts No Longer Read Them [BUG-074, FIXED, guarded]

**Trigger:** A host-path audit on the maintainer Mac found four of five agent hosts
(VS Code, Antigravity, Codex and Hermes) reading elsewhere than the installer wrote.
The installer also refused to install unless Codex was present.
**Root cause:** Adapters were written against older host layouts. VS Code's
Copilot harness reads `~/.copilot/mcp-config.json`; the editor `mcp.json` (key
`servers`) belongs to the deprecated Local harness. Antigravity's App, IDE and CLI
share `~/.gemini/config/mcp_config.json`, and its schema has no `alwaysAllow`.
`PATH` resolved a stale `codex` (0.144.4) and `hermes` (1.0.2) while the apps
bundled 0.166.0 and 1.0.6. The host list named Codex as mandatory.
**Solution:** Each adapter writes the host's documented file. Retirement of an
earlier release's entry from a deprecated file is limited to an installer-owned
manifest entry, or to a structural Elefante runtime entry under customer adoption.
Codex and Hermes run the CLI bundled in their app. Hermes is registered through
`hermes config set/get/unset`, because `hermes mcp add` prompts and cancels without
a terminal. No host is required.
**Evidence:** A scratch-home run through the real bundled Codex and Hermes CLIs
configured five hosts and uninstalled them. The Hermes `config.yaml` was byte-identical
after a set and unset round trip on both Hermes builds, and the user's other servers
survived. The live files were hashed before and after and did not change.
**Guard:** `pytest tests/test_install_setup.py tests/test_verified_recovery.py tests/test_installer_gui.py tests/test_developer_routing.py -q`. The release lane passes `--host codex` explicitly so its doctor check still proves a connected host.
**Lesson:** An installer must target the file the host reads today, not the one it read when the adapter was written. Verify it against the host's current documentation and the installed binary, not against the paths on disk.

<a id="issue-31"></a>

## Issue #31: Uninstall Deleted a Parent Object the User Already Had [BUG-075, FIXED, guarded]

**Trigger:** The v2.18 live proof installed every adapter into a copy of the maintainer's real host files, then ran the product uninstall. Seven of nine files came back byte for byte. Two did not: Cline's and Antigravity's settings files went from `{"mcpServers": {}}` (23 bytes) to `{}` (3 bytes).
**Root cause:** Both files ship with the user's own empty `mcpServers` object. Install added Elefante's entry inside it. Uninstall removed the entry and then removed every parent object the removal left empty, without asking who had created that parent. The same rule applied to Zed's `context_servers`, VS Code Copilot's `mcpServers` and Pi's `mcpServers`.
**Solution:** Install now records `preexisting_depth`, the number of parent objects that already existed before Elefante's entry was added (`preexisting_container_depth`, read before any `setdefault`). Uninstall removes an emptied parent only when the installer created it. A parent the installer created is still removed, so a file that had no `mcpServers` goes back to having none. A manifest written before this change has no `preexisting_depth` and keeps the earlier rule.
**Evidence:** Rehearsal on copies of the real files before the fix: two of nine files differed after uninstall. `tests/test_uninstall_restores_user_containers.py` has nine tests; six fail against the previous code and all nine pass with the fix. The three that pass either way pin the other side of the rule: containers the installer created are still removed, and a user's own server next to ours is untouched.
**Guard:** `pytest tests/test_uninstall_restores_user_containers.py tests/test_install_setup.py tests/test_additional_host_adapters.py -q`
**Lesson:** "Remove what you added" and "remove what became empty" are different rules. An uninstaller that restores a user's file has to know which structure existed before, so record it at install time, not infer it at removal time.


<a id="issue-32"></a>

## Issue #32: A Host That Starts Its MCP Server in `/` Blocked Every Call [BUG-076, FIXED, guarded]

**Trigger:** The first-time-user install of v2.18.0 for Cline reported a verified Recall. A real Cline agent then said it had no stored preferences: both Recall and search returned `blocked` / `PROJECT_REQUIRED` with `PROJECT_ROOT_TOO_BROAD`, and a rule stored a moment earlier was unreachable.
**Root cause:** In strict mode the server takes the project from the working directory the bridge sends when a call omits `workspace` (`stdio_bridge.py:47`). VS Code starts Cline's stdio server with working directory `/` (live process: cwd `/`, no `ELEFANTE_CLIENT_CWD`). `/` and the home folder are rejected as too broad (`project_registry.py:178`). Cline gives Elefante no other signal: its MCP client is built with `capabilities: {}` and registers no `roots/list` handler (installed 4.1.30 bundle), and the entry has no workspace variable (`${workspaceFolder}`: 0 hits). The install check and the installer's acceptance both passed because each supplied the workspace explicitly, so neither exercised the host path.
**Options measured and rejected:**
- *Pin one project in the host entry* (`cwd` or `ELEFANTE_CLIENT_CWD`). It makes calls succeed, but with two registered projects every call that omits `workspace` silently uses the pinned one: an agent working in Beta reads and writes Alpha, and an unregistered folder is no longer blocked. That trades a loud failure for silent cross-project exposure, which the product promises is zero. Not shipped; `test_no_entry_pins_a_project_for_cline_or_pi` guards it.
- *Ask the client for MCP roots.* The SDK server side can, but Cline does not advertise or answer roots.
- *A Cline-only rule file in `~/Documents/Cline/Rules`.* Works only where Cline reads it, writes outside Elefante's folders, and needs its own uninstall tracking. Tool descriptions reach every host and need none of that.
**Solution:** One function, `_workspace_recovery_hint`, produces the block text per cause (`PROJECT_ROOT_TOO_BROAD`, `PROJECT_CONTEXT_REQUIRED`, `PROJECT_NOT_REGISTERED`, `PROJECT_CONTEXT_AMBIGUOUS`, other) and the error codes are unchanged. Search and every other strict handler share it through `_project_block_payload`; Recall uses it inside its fixed seven-field payload. The `workspace` parameter description on Memory and Recall now says to pass the absolute project folder on every call and why. The Recall description, the grounding prompt, `docs/reference/tools.md` and the Codex guidance block carry one explicit exception to "do not retry": a block that asks for `workspace=` is answered with one more call.
**Evidence:** Reproduced with Cline's exact registration and cwd `/`: search `PROJECT_ROOT_TOO_BROAD`, Recall `blocked`; with the project path supplied both resolve. End to end on the changed code in a scratch home (real `python -m src.mcp.server`, cwd `/`, two projects): the blocked search and Recall both name `workspace=`, and after passing it each project's Recall returned its own decision and none of the other's. The real store hashes were identical before and after. `tests/test_host_workspace_guidance.py` has seven tests; five fail on the previous code and all seven pass with the fix.
**Not proven:** Whether a real Cline agent follows the guidance and retries with `workspace`. The earlier headless spike showed an agent calls Recall when a rule says so (5 of 5, one model) but did not measure this. Recall also carries no directives (it is a minimal-response tool by design), so an always-on rule stored as a directive is not delivered on the Recall path; that is recorded as GAP-060.
**Guard:** `pytest tests/test_host_workspace_guidance.py tests/test_project_scoping.py tests/test_mcp_daemon.py -q`
**Lesson:** A check that passes because it supplies the input a host will not supply proves nothing about that host. Test the host's real launch directory, and prefer an error that states the recovery over one that states only the failure.



## Cross-bug pattern (extracted to `../lessons.md`)

The five most-recurring rules from the issues above:

1. **Read error messages literally** — "cannot be a directory" means don't pre-create. Issue #1.
2. **Library changelogs first** — version bumps break things. Issues #1, #4.
3. **Don't be helpful with resources libraries own** — eager mkdir, eager validation, eager state setup. Issues #1, #4.
4. **A live process is not a working UI** — pixels are the only proof. Issue #11.
5. **Test both positive and negative guard paths** — guards interact silently. Issue #12.

Distill any new repeating rule into `../lessons.md`. Postmortems hold the bug-specific narrative; `lessons.md` holds the cross-bug edge.

---

## Full historical narrative

The pre-distillation full narrative — including Cognitive Failure Analysis sections, "Why This Took So Long" reflections, Methodology Failures tables, Prevention Protocols, code-block solutions in full, and original Symptom/Problem prose — is preserved verbatim at [`_archive/installation-full.md`](_archive/installation-full.md).

This file (`installation.md`) is the **active retrieval surface** — atomic Trigger/Root cause/Solution/Lesson chunks that Elefante surfaces at high signal-per-token. The archive is the **historical context surface** — open it when the distilled chunk is insufficient and you need the full debugging arc.

Distilled here = what Elefante surfaces. Archived next to it = what informed the distillation. Neither is lost.
