---
status: IMPLEMENTED ON main — NOT RELEASED (W1 to W6 done; release pending the owner's version decision)
target: next minor release after v2.17.0 (2.18.0 proposed)
authority: design-only; the released contract is docs/how-to/configure-ide.md and agents/manifests/ide-integration.yaml
related:
  - agents/manifests/ide-integration.yaml
  - docs/how-to/configure-ide.md
  - scripts/setup/host_selection.py
---

# Host coverage: one clear install path per host

For an agent starting cold. Everything needed is in this file or in a URL it names. Each fact says how it was checked. **Verified** = observed on 2026-12-19 by running a command or reading the named source. **UNVERIFIED** = read from a doc, not run. **UNKNOWN** = not checked. Never raise a status without running the check.

## 1. Where everything is

| Thing | Location |
|---|---|
| Repository | GitHub `ElefanteAI/elefante`. Owner's checkout: `~/Documents/Codex/elefante`. Written against `main` at `1f35a91`. |
| Rules | `AGENTS.md`, then `agents/orchestrator.md` (the Loop, Five Gates), `docs/how-to/close-a-feature.md` (closure). Read `workspace/ISSUES.md` before editing. |
| Plan state | `workspace/PLANNING.md` (§2.3 release state, §3.7 upcoming, §6.5 spike evidence) |
| Host code | `scripts/setup/`: `host_selection.py`, `install.py`, `install_manifest.py`, `configure_cursor_kiro.py` (JSON hosts), `configure_cli_agents.py` (CLI hosts), `configure_additional_hosts.py` (Zed, Continue), `configure_vscode_bob.py`, `configure_antigravity.py`. **Every bare file name in this plan lives in `scripts/setup/` unless a full path is given.** New files this plan creates: `scripts/setup/configure_deepseek_harness.py`, `tests/test_deepseek_harness_adapter.py`, `workspace/proposals/director-reply.md` (v3, not now). |
| Host registry and docs | `agents/manifests/ide-integration.yaml`, `docs/how-to/configure-ide.md`, `docs/how-to/install.md`, `scripts/README.md`, `docs/README.md` |
| macOS installer window | `scripts/ci/installer_app.swift` |
| Tests | `tests/test_install_setup.py`, `tests/test_additional_host_adapters.py`, `tests/test_installer_gui.py`, `tests/test_developer_routing.py`, `tests/test_verified_recovery.py` |

### Working rules (each one cost a failed run)

1. Branch from `main`. Never commit to `main`. Merge with `gh pr merge N --merge --match-head-commit <sha>` after every check passes.
2. Push over SSH: `git push git@github.com:ElefanteAI/elefante.git <branch>`. The `gh` OAuth token is refused for `.github/workflows/*`.
3. Test environment, because the checkout's `.venv` may lack `fastembed`:
   `uv venv --python 3.11 /tmp/ef-venv && VIRTUAL_ENV=/tmp/ef-venv uv pip install --require-hashes -r requirements.lock && VIRTUAL_ENV=/tmp/ef-venv uv pip install pip pytest-asyncio setuptools wheel`
   Run: `T=$(mktemp -d); HOME=$T ELEFANTE_DATA_DIR=$T/data ELEFANTE_CONFIG_PATH=$PWD/config.yaml /tmp/ef-venv/bin/python -m pytest tests -q -p no:cacheprovider`
   Baseline at `1f35a91`: **1258 passed, 13 skipped, 2 deselected**.
4. Never run the installer or an adapter against the real home, except in W6 and only after the owner approves. Everywhere else use `HOME=$(mktemp -d)` plus the host's own override variable (`CODEX_HOME`, `HERMES_HOME`, `DSH_HOME`). Hash real config files before and after (`shasum -a 256`) and report that they are unchanged.
5. Do not call `elefante-DashboardOpen` against a test daemon: it kills whatever listens on port 8000.
6. Stop a scratch daemon by its listening PID: `kill $(lsof -tiTCP:8765 -sTCP:LISTEN)`. The PID from `$!` is a wrapper and killing it leaves the daemon running. The daemon also listens on 8000; confirm both ports are free afterwards.
7. Code and docs change in the same PR. Add each user-visible change to `CHANGELOG.md` under `[Unreleased]`.
8. Setup scripts must not import dependency-backed modules at load time (BUG-042): the installer runs on the system Python before the app venv exists. The system Pythons on the owner's Mac have no `yaml` module (verified).

### State of the owner's Mac when this was written (verified)

Elefante is **not installed or running**: no `~/.elefante`, nothing on ports 8765 or 8000, no launchd plist, no Elefante entry in any host configuration.

| Installed (version) | Not installed |
|---|---|
| VS Code 1.151.0, Cline extension 4.1.30, Hermes Agent app 1.0.6 (stale 1.0.2 CLI on `PATH`), Antigravity App 2.3.1 and IDE 2.6.0, ChatGPT app 26.1027.30824 (bundles `codex-cli` 0.166.0; stale 0.144.4 in `~/.local/bin`), DeepSeek Harness 0.3.0-rc.4, Grok CLI 1.0.62 (`~/.grok/bin/grok`), Cloudroom 208.0.0 | Claude Code, Pi, Devin, Kiro, Zed, JetBrains IDEs, Agent Zero |

## 2. Goal, non-goals, proof levels

**Goal:** every host in §3 has one documented install path that the installer follows, an uninstall that restores the host's file, and an honest statement of what was proven.

**Non-goals:** new tools or memory features; Windows paths for the new hosts (untested, skipped without error); vendor certification; any Windsurf claim; building v3 (§9); changing the loopback-only daemon.

| Level | Meaning |
|---|---|
| P1 | The adapter wrote the documented entry and the host's own reader (its CLI or loader) reads it back. |
| P2 | The host itself connects to a live daemon and lists the 18 tools. No model needed. |
| P3 | A model-driven agent calls `elefante-Recall`. |

## 3. Per-host facts

"Checked by": **D** = official docs page read; **H** = installed binary's `--help`; **S** = installed app source read; **T** = tried in a scratch home. Hosts marked "shipped" were written in PR #49 and have only P1 proof.

| Host (installer id) | On this Mac | Where Elefante goes | Checked by | In repo today | 2.18 action |
|---|---|---|---|---|---|
| VS Code with Copilot (`vscode-copilot`) | yes, 1.151.0 | `~/.copilot/mcp-config.json`, key `mcpServers`; `$COPILOT_HOME` moves the folder | D code.visualstudio.com/docs/agents/reference/mcp-configuration | shipped | prove P2 |
| Cline (`cline`) | yes, extension 4.1.30 | `~/.cline/data/settings/cline_mcp_settings.json`, key `mcpServers` | D docs.cline.bot/mcp/adding-and-configuring-servers; T the extension launched the bridge from this file (branch `spike/cline-only`) | shipped | prove P2 |
| Hermes Agent (`hermes`) | yes, app 1.0.6 | `hermes config set mcp_servers.elefante '<json>'`, stored in `~/.hermes/config.yaml`; `HERMES_HOME` moves it | D hermesagent.com/docs/user-guide/features/mcp; T set then unset returned the file byte for byte | shipped | prove P2 |
| Antigravity (`antigravity`) | yes, App 2.3.1, IDE 2.6.0 | `~/.gemini/config/mcp_config.json`, key `mcpServers` | D antigravity.google/docs/mcp | shipped | prove P2 |
| ChatGPT app with Codex (`codex`) | yes, 26.1027.30824 | `~/.codex/config.toml`, written by the bundled `codex mcp add` (the app, CLI and IDE extension share the file) | D developers.openai.com/codex/mcp; H bundled CLI 0.166.0 | shipped | label only (W5) |
| Claude Code (`claude-code`) | no (`~/.claude.json` exists, no CLI) | `claude mcp add --scope user`, stored in `~/.claude.json` | D code.claude.com/docs/en/mcp | adapter exists | none |
| Kiro (`kiro`) | no | `~/.kiro/settings/mcp.json`, key `mcpServers` | D kiro.dev/docs/mcp/configuration | adapter exists | none (see §8) |
| Zed (`zed`) | no | `context_servers` in `~/.config/zed/settings.json` | D zed.dev/docs/ai/mcp | adapter exists | none |
| Cursor, now documented as Grok Build (`cursor`) | no app | docs say `~/.cursor/mcp.json`, key `mcpServers`, and mark `type` required for stdio | D docs.grok.com/build/agents-window/mcp | adapter writes that file without `type` | none (see §8) |
| **Grok CLI** (`grok`, new) | yes, 1.0.62 | `~/.grok/config.toml`, table `[mcp_servers.<name>]` | H `grok mcp add --help`; the README the CLI installs at `~/.grok/README.md`; T `grok mcp list --json` reads it | missing | **W1** |
| **Pi** (`pi`, new) | CLI not on PATH; `~/.pi/agent` exists | `~/.pi/agent/mcp.json`, key `mcpServers` | D raw.githubusercontent.com/earendil-works/pi/main/packages/coding-agent/docs/mcp.md; T installed Pi 1.10.0 into a temp folder | missing | **W2** |
| **DeepSeek Harness** (`deepseek-harness`, new) | yes, 0.3.0-rc.4 | a row in `<DSH home>/profiles/<profile>/cordis.patch.yml` | S app.asar; D docs/user/guide/mcp-memory.md in github.com/deepseek-ai/deepseek-harness | missing | **W3** |
| Devin, formerly Windsurf | no | `~/.config/devin/mcp_config.json`, key `mcpServers` (Devin CLI v3000.3 or newer) | D docs.devin.ai/cli/extensibility/mcp/configuration | none | docs only (W4) |
| JetBrains AI Assistant | no | Settings → Tools → AI Assistant → Model Context Protocol (MCP) → Add, paste `{"mcpServers": {...}}` | D jetbrains.com/help/ai-assistant/mcp.html | none | docs only (W4) |
| Agent Zero | no | Settings → MCP/A2A → External MCP Servers → Open, JSON `mcpServers` | D agent-zero.ai/p/docs/mcp-a2a/ | none | docs only (W4) |
| Cloudroom | yes, 208.0.0 | no MCP setting of its own found; each agent it runs reads that agent's config | D core/docs/harnesses.md (keyword search only) | none | one sentence (W4) |

### Facts that contradict easy assumptions

1. **Corrected:** the Grok CLI **does** read `~/.cursor/mcp.json` (and `~/.claude.json`, `.mcp.json`), but only `grok inspect` shows it. `grok mcp list --json` and `grok mcp get` show `config.toml` entries only, and `grok mcp doctor` listed other sources but did not flag them. Observed on 1.0.62 in a scratch home: a server written only to `~/.cursor/mcp.json` printed `fromcursor (stdio) .mcp.json [cursor]` in `grok inspect` and was absent from `grok mcp list --json`. When both files define `elefante`, `grok inspect` showed one entry, ours from `config` (the Grok config wins), so there is no duplicate. This is why the Grok adapter fingerprints `grok mcp list`, which cannot see other tools' files. Earlier versions of this plan said the opposite; that came from reading `list` instead of `inspect`.
2. DeepSeek Harness has no `mcpServers` JSON; it composes MCP servers from YAML patch rows. Pi has built-in MCP; it needs no extension.
3. "Codex" is now the ChatGPT app (it bundles the `codex` CLI). The installer id stays `codex` because the manifest and tests use it.

## 4. Workstreams

Every workstream ends with tests, docs, a CHANGELOG line and the proof level it reached. Do them in the order in §6.

### W1. Grok CLI adapter (`grok`)

**Why:** `grok` is installed on the owner's Mac and the installer does not know it.

**Observed (T, scratch HOME, grok 1.0.62):**
- `grok mcp add <name> -e K=V -e K2=V2 -- <cmd> <args>` writes `[mcp_servers.<name>]` to `~/.grok/config.toml`; repeated `-e` works; `-t http -H 'Name: value' <url>` writes an HTTP entry. `-s user` is the default.
- `grok mcp add` on an existing name **overwrites it without asking**. The adapter must check first.
- `grok mcp remove <name>` removes it; the file then had no `elefante` table.
- `grok mcp list --json` returns one list of every configured server (`name, command, args, env, enabled, scope`). There is **no per-server `get`**.
- grok rewrites its config file and drops comments (the owner's file has none).
- `grok mcp doctor [NAME] --json` tests connectivity. Down-state output was seen; healthy output was not (UNKNOWN).
- (T) `grok mcp doctor` and `grok inspect` both load servers from `~/.claude.json`, `.cursor/mcp.json` and `.mcp.json`, below `config.toml` in priority (docs.grok.com/build/features/mcp-servers). `grok mcp list --json` shows `config.toml` entries only. With both a Claude or Cursor entry and ours named `elefante`, `grok inspect` showed exactly one entry (ours, origin `config`), so there is no duplicate. The real `~/.claude.json` on this Mac holds no MCP server names.

**Build:**
1. `host_selection.py`: add `grok` to `SUPPORTED_HOSTS`, `HOST_LABELS` ("Grok CLI"), `CLI_HOSTS`. **Finding the binary:** `host_executable()` (`scripts/setup/host_selection.py:98`) only checks app bundles and then `shutil.which`, and the installer runs with a minimal `PATH`. Add a home-relative candidate list, e.g. `HOME_EXECUTABLES = {"grok": (".grok/bin/grok", ".local/bin/grok")}`, and make both `detect_supported_hosts` and `configure_detected_cli_hosts` use it, so the binary found at detection is the binary that runs the commands.
2. `configure_cli_agents.py`: add `("grok", "grok")` to `CLI_BINARIES`, extend `host_commands` and the `tool` map. Registration is the stdio bridge, same as the other CLI hosts, with `ELEFANTE_CLIENT_TOOL=grok`: `add = [grok, "mcp", "add", "elefante", "-e", K=V ..., "--", python_cmd, "-m", "src.mcp.stdio_bridge"]`. It is the bridge, not HTTP, because nothing in grok's docs says it recovers from an expired HTTP session, and the bridge does (BUG-055).
3. Fingerprint: `get` must cover only the `elefante` entry. Use `get = [python_cmd, "-c", <inline stdlib snippet>, grok]` that runs `grok mcp list --json`, prints the canonical JSON of the entry named `elefante`, and exits 1 when absent. Inline, so it still works at uninstall. The existing flow treats `get` exit 0 as "present". Fallback if this proves brittle: hash the whole list, which fails safe (uninstall reports "preserved").
4. Never call `add` when a non-owned `elefante` exists: `configure_cli_host` already returns `already-present` in that case; add a test, because grok would not stop you.

**Tests** (copy the Hermes tests in `tests/test_install_setup.py` that use a fake `runner`): command shape; round trip with install then uninstall; user-owned entry untouched and `add` never called; another user server added after install does not block uninstall of ours.

**Proof:** P1 `grok mcp list --json` shows the entry; P2 `grok mcp doctor elefante --json` against a live scratch daemon (§7); record the healthy output.

### W2. Pi adapter (`pi`)

**Why:** Pi has built-in MCP and a stable file. Pi is not installed on this Mac, so you can only reach P1 and a scratch-install P2.

**Observed:**
- (D) Pi reads `~/.pi/agent/mcp.json` (user) and `.pi/mcp.json` (project, only if trusted). Entry shape matches other clients: `command`, `args`, `env`, `cwd`, `url`, `headers`; `enabled: false` keeps an entry without connecting; Pi keeps unknown fields and a mistyped field changes behaviour silently.
- (T) `npm install --prefix <tmp> --ignore-scripts @earendil-works/pi-coding-agent` gave Pi 1.10.0 (needs Node ≥ 22.19; this Mac has Node 25.9.0). With `HOME` pointed at a scratch folder: `pi mcp add elefante --env ELEFANTE_CLIENT_TOOL=pi -- <cmd> <args>` wrote `~/.pi/agent/mcp.json` with `command`, `args`, `env`; `pi mcp remove elefante` left `{"mcpServers": {}}`; `pi mcp list` printed `No MCP servers configured` and exited 0 when empty, and exits 1 when an enabled server fails to connect (D). A first attempt with `-e` instead of `--env` registered a bogus command. Do not use `-e`.
- (T) `~/.pi/agent` already exists on the owner's Mac (files `auth.json`, `models-store.json`) while no `pi` CLI is on `PATH`. Nothing in them was read.

**Build:** use the JSON adapter family, not the CLI, so uninstall needs no Pi binary.
1. `host_selection.py`: add `pi` to `SUPPORTED_HOSTS`, `HOST_LABELS` ("Pi"), `JSON_HOSTS`. Detect by `~/.pi/agent` existing or `pi` on `PATH`.
2. `configure_cursor_kiro.py` (line numbers at `1f35a91`): add `"pi": home / ".pi" / "agent" / "mcp.json"` to `candidate_paths` (line 126); add `"pi"` to the default `selected` set (line 156) and to the `--host` choices (line 182); change line 172 `include_disabled=host != "gemini"` to `host not in {"gemini", "pi"}`, and line 173 `include_cwd=host != "cline"` to `host not in {"cline", "pi"}`. Without those two edits Pi would receive a `disabled: false` field it ignores (Pi's flag is `enabled`; unknown fields are kept and silently change nothing) and a `cwd` it does not need (`PYTHONPATH` already resolves the module). `host_is_detected` already treats the entry's parent folder (`~/.pi/agent`) as the host root, so Pi is detected on this Mac even though its CLI is absent; that is the same rule as Cursor and Kiro, so state it in the docs.
3. Write only `mcpServers.elefante`; keep `$schema` and every other key. The adapter reformats JSON (indent 2) as it does for every JSON host.

**Tests** (copy the Cline tests: `test_cline_adapter_*`): writes only our entry and keeps others; absent host does nothing and creates nothing; user-owned entry untouched; uninstall restores the other servers.

**Proof:** P1 `pi mcp list` in a scratch HOME reads the entry. P2 `pi mcp list` against a live scratch daemon exits 0 and lists the tools. Both need no model and no login.

### W3. DeepSeek Harness adapter (`deepseek-harness`)

**Why:** installed on the owner's Mac (0.3.0-rc.4); it has no JSON config and no `mcp add` command, so none of the existing adapters fit.

**Observed (S = installed `app.asar`, D = its published docs, T = scratch run):**
- (S) The DSH home is `$DSH_HOME`, else `~/.dsh`; the code also accepts an explicit configured path with higher precedence. No place where the Desktop app sets one was found: `desktop/settings.json` does not exist on this Mac and no home-path key turned up. **UNKNOWN**; the adapter uses `$DSH_HOME` then `~/.dsh`, and the docs must say so.
- (S) Layers, in order: bundle layers, then `<home>/profiles/<profile>/cordis.patch.yml`, then `<home>/cordis.patch.yml` (outranks the profile file; applies to every profile), then `--patch` overlays. The profile-migration code reads a missing profile file as `[]`; the general loader was not checked.
- (S) A patch file must be a YAML list. A new row needs an `insert` entry; an entry with only an `id` edits an existing row and warns `entry not found` otherwise (source: `cordis-plugin-include`). An empty or comments-only file fails with `Expected a patch list`. A new profile's file is exactly:
  ```
  # Your patch layer for this dsh profile, applied after every bundle layer:
  # a top-level YAML array of loader patch entries (id-targeted config
  # overrides, disables, and insert lists; `!!js` expressions allowed).
  []
  ```
- (T) PyYAML: `[]` loads as an empty list; `[]` followed by an appended `- insert:` fails to parse; comments-only and empty load as `None`.
- (S) This Mac: only the `desktop` profile exists. Its file has 7 entries, each with `id`, `name`, `config`, none with `insert`; one `!!js` tag, three comment lines, LF endings, no tabs.
- (S) The MCP manager is composed in the Web and Desktop profiles (D `docs/subsystems/mcp.md`). Its server-row plugin is `@deepseek-ai/dsh-mcp-manager/server`; row fields: `serverName`, `transport` (`stdio` or `streamable-http`), `command/args/env/cwd`, `url`, `headers`, `enabled`, timeouts, `reconnect`, `toolLoading`. `failOnStartupError` is not a row field. A row whose `serverName` is already held fails and the earlier one keeps serving. The Connectors page lists only rows with that plugin name.
- (D) The client reconnects after a dropped connection and after an expired Streamable HTTP session (HTTP 404), so an HTTP row survives a daemon restart.
- (S) `dsh` is not on `PATH`; the launcher is `/Applications/DeepSeek Harness.app/Contents/Resources/runtime/cli/bin/dsh`. In a scratch `DSH_HOME`, `dsh --profile web --dump-config` printed the composed tree; `--dump-default-config` omits the user layer, so use `--dump-config`. A DSH user reports `--profile desktop --dump-config` is refused because Electron manages that profile; that was not run (UNVERIFIED).
- HTTP, not the stdio bridge: DSH supports it, the daemon serves it at `http://127.0.0.1:8765/mcp/`, and the daemon sets no authentication on `/mcp` (same exposure as the bridges today). The MCP SDK leaves DNS-rebinding protection off for a server built without settings, which is the daemon's case (S, SDK source).

**The row** (appended inside a marked block):
```yaml
# >>> ELEFANTE MANAGED MCP SERVER START
- insert:
    - id: mcp-server-elefante
      name: '@deepseek-ai/dsh-mcp-manager/server'
      config:
        serverName: elefante
        transport: streamable-http
        url: http://127.0.0.1:8765/mcp/
        headers:
          X-Elefante-Client-Tool: deepseek-harness
# <<< ELEFANTE MANAGED MCP SERVER END
```
`serverName: elefante` yields tools named `mcp__elefante__<tool>` (D). The header sets provenance (`src/mcp/server.py:892`); its value must stay under 128 characters.

**Build** (new file `scripts/setup/configure_deepseek_harness.py`). **Wiring:** add the host id to `ADDITIONAL_HOSTS`, and call the new module from `configure_detected_additional_hosts()` in `configure_additional_hosts.py`, which `install.py` already calls (lines 2338 to 2352); return `{"deepseek-harness": bool}` in the same results dict so `install.py` needs no change. Add the default `selected` entry there too. Also add the host to `host_selection.detect_supported_hosts` and `installer_app.swift`:
1. **Find the home:** `$DSH_HOME` if set and non-empty, else `~/.dsh`. **Target profiles:** only `desktop` and `web`, and only if `<home>/profiles/<name>/cordis.patch.yml` already exists. Never create a profile or a file; never touch `package.json`, `cordis.yml`, the home-level file, or run `dsh plugin add`. **Detect** `DeepSeek Harness.app` in `/Applications` or `~/Applications`, or `<home>/profiles` present.
2. **No in-process YAML import.** The installer runs on the system Python before the venv exists, and that Python has no `yaml` (T, both interpreters). Validate with a short script run by the **venv Python** (`infer_repo_python(root_dir)`, which has PyYAML from the lock) as a subprocess: it loads with a loader that ignores unknown tags, prints the item count, and never writes. If validation cannot run, write nothing and say why.
3. **Refuse and write nothing** when: the file contains `\r\n`; the validated content is not a list; the file has no list items and is not exactly the `[]` template (comments-only or empty); the profile file or `<home>/cordis.patch.yml` already holds `id: mcp-server-elefante` or `serverName: elefante` outside our unchanged block; our markers occur more than once.
4. **Write:** if the non-comment content is exactly `[]`, replace that `[]` line with the block; otherwise append the block at the end (add one newline first if the file does not end with one). Everything before the insertion point stays byte for byte. Re-read just before the atomic replace and abort if the file changed (DSH can write it too).
5. **Validate again** after writing: a list, one more item than before, our row present. On failure restore the original bytes and report.
6. **Ownership:** `record_emitted_text_block` with surface `deepseek-harness`. **Extend `install_manifest._remove_text_block`** with an optional `restore_if_empty` value (`"[]\n"`) stored in the record: when removal leaves no non-comment, non-blank line, write that text so the file never ends up comments-only. Today's code would leave a comments-only file, which DSH refuses to boot. Cover both the original-was-`[]` and the appended case.
7. **Register the host:** `deepseek-harness` in `SUPPORTED_HOSTS`, `HOST_LABELS` ("DeepSeek Harness"), `ADDITIONAL_HOSTS`, the Swift host list, `src/integrations/event_adapters.py` (`HOST_FAMILY_BY_ID`), and a row in `agents/manifests/ide-integration.yaml` (status `partial`).

**Tests** (new `tests/test_deepseek_harness_adapter.py`; copy the Zed and Continue tests in `tests/test_additional_host_adapters.py`): the `[]` template case; a real-shaped file (comments, `!!js`, 7 items) keeps its bytes as a prefix; install then uninstall restores both files byte for byte; a user-edited block is preserved on uninstall; a foreign `serverName: elefante` is untouched; a missing profile or file creates nothing; CRLF, comments-only and invalid YAML are refused; both `desktop` and `web` profiles are handled; a second install changes nothing.

**Proof:** P1 in a scratch home **(verified to work)**: `DSH_HOME=$S/dsh dsh --profile web --dump-config` creates `$S/dsh/profiles/web/` with a `cordis.patch.yml` that is exactly the `[]` template, and exits 0 without credentials. After replacing the `[]` line with the row, the same command printed the row under `# == <path>/cordis.patch.yml` (`mcp-server-elefante`, count 1) and exited 0; `dsh-mcp-manager` appears in the composed web tree. So P1 = run the adapter against that scratch `DSH_HOME`, run `--dump-config`, require the row; uninstall, run it again, require its absence and byte-identical file. P2: start `dsh web` in the scratch home on a free port with a scratch daemon up, and look for new `InitializeRequest` or `ListToolsRequest` lines in the daemon's stderr. Whether the web profile boots without model credentials is **UNKNOWN**; if it does not, record P1 only and say why. P3 on the owner's Mac is manual: restart DSH Desktop, open a new session, ask it to call `mcp__elefante__elefante-Recall`. Hot reload of the profile file is **UNVERIFIED**: check once without restarting, restart if the tools do not appear, and record which happened.

### W4. Documentation-only hosts

No installer code. Add one subsection per host to `docs/how-to/configure-ide.md` under "Manual fallback", each as: where the file is (from §3), the exact snippet to paste, how to confirm, how to remove. Mark each **community tier** with the line "Elefante does not write this file; the host's own tools are the only supported way to change it."

| Host | Snippet (stdio bridge; values from the installed runtime) | Confirm |
|---|---|---|
| Devin (formerly Windsurf) | `~/.config/devin/mcp_config.json` `{"mcpServers":{"elefante":{"command":..., "args":["-m","src.mcp.stdio_bridge"], "env":{...,"ELEFANTE_CLIENT_TOOL":"devin"}}}}`; or `devin mcp add -s user elefante -- <python> -m src.mcp.stdio_bridge` | `devin mcp list` |
| JetBrains AI Assistant | Settings → Tools → AI Assistant → Model Context Protocol (MCP) → Add → JSON configuration → paste the same `mcpServers` object, level "global" | the server appears in the MCP table with tools |
| Agent Zero | Settings → MCP/A2A → External MCP Servers → Open → paste the `mcpServers` object. **Docker:** Agent Zero's container cannot reach a daemon on the host's `127.0.0.1`; its docs give `host.docker.internal` for macOS and Windows, but the daemon refuses non-loopback binding by default. State that Agent Zero in Docker is **not supported** until that is tested. | its status dot is green |
| Cloudroom | one sentence: Cloudroom runs other harnesses (Claude Code, Pi, others); register Elefante with each harness. Cloud sandboxes cannot reach a daemon bound to the owner's loopback. | n/a |

Do not describe Windsurf as a supported product anywhere; its docs now describe Devin. Keep the manifest row `id: windsurf` (status `planned`) because the event adapters and tests reference it, but change its `notes` to say it is succeeded by Devin.

### W5. Name and label fixes (small, do inside W1 to W3 PRs)

1. `HOST_LABELS["codex"]`: change `"Codex"` to `"ChatGPT app (Codex)"`. The label reaches the customer through `connected_agents` in `src/core/verified_recovery.py:1266`. Tests that assert the string: `tests/test_install_setup.py:289` (checks `"Codex"` appears in the install guide and docs index, so either keep the word "Codex" in those docs or change the assertion). `tests/test_home_control.py:1480` and `:1513` use a hard-coded fake payload that does not read `HOST_LABELS`; they need no change. Re-run `grep -rn '"Codex"' tests` after the edit and fix whatever actually fails. Keep the id `codex`.
2. `docs/how-to/configure-ide.md` and `install.md`: where they say "Codex", write "ChatGPT app (Codex)" on first use and `codex` for the id and CLI.
3. Cursor row: the docs now describe the product as Grok Build, and the Grok CLI also reads `~/.cursor/mcp.json` (verified with `grok inspect`). Keep the id `cursor`; add the note "documented as Grok Build" in the manifest `notes`. Do not rename.

### W6. Live proof (P2) on the owner's Mac, and cleanup

Do this last, in one sitting, because it registers Elefante in the owner's real host configs and must be reversed. **Stop and ask the owner before step 3.**

1. Back up every real file you will touch into `~/elefante-host-backups/<timestamp>/` (copy, keep modes) and record `shasum -a 256` of each: `~/.codex/config.toml`, `~/.hermes/config.yaml`, `~/.cline/data/settings/cline_mcp_settings.json`, `~/.copilot/mcp-config.json` (if present), `~/.gemini/config/mcp_config.json`, `~/.grok/config.toml`, `~/.dsh/profiles/desktop/cordis.patch.yml`.
2. Start a daemon from the repo build: `cd <repo>; ELEFANTE_DATA_DIR=<scratch>/data ELEFANTE_CONFIG_PATH=$PWD/config.yaml PYTHONPATH=$PWD /tmp/ef-venv/bin/python -m src.mcp.daemon`. Port 8765. A scratch data directory keeps real memory out of it. Check `curl http://127.0.0.1:8765/health` returns `{"status":"ok",...}`.
3. Run the **installer's host step** (not hand-edits) for the owner's hosts with the venv Python, e.g. `python scripts/setup/configure_cli_agents.py --host hermes --host grok`, `python scripts/setup/configure_cursor_kiro.py --host cline`, and so on, so the adapters are what gets tested. The installer manifest is written to `~/.elefante/install-manifest.json`; that creates `~/.elefante`, remove it at the end only if empty after uninstall.
4. For each host, record the proof level reached and the exact evidence:
   - **Pi (scratch install):** `pi mcp list` exits 0 and shows the tools.
   - **Grok CLI:** `grok mcp doctor elefante --json`; record the healthy output (it has not been seen yet).
   - **Hermes:** `hermes mcp test elefante`.
   - **Cline, VS Code, Antigravity, DeepSeek Harness, ChatGPT app:** open the host, confirm the server is listed with tools, and call `elefante-Recall` once if the host lets you. Daemon-side proof for every host: count `Processing request of type` lines in the daemon's stderr that arrive after you opened the host, and read the provenance tool name from a write (see §7). If a host cannot be driven without the owner, say **not exercised** and stop.
5. **Uninstall through the product**, not by hand: `python scripts/lifecycle/uninstall_elefante.py --home $HOME --apply`. Then hash the files from step 1 again; every one must equal its recorded hash. Any difference is a bug in the adapter: report it, do not fix it by editing the host file.
6. Stop the daemon by its listening PID (rule 6), confirm ports 8765 and 8000 are free, `~/.elefante` is gone, and `launchctl list | grep elefante` is empty.

### W7. Docs, manifest, version

Per host added or changed: a row or update in `agents/manifests/ide-integration.yaml` (`status: partial`, `doc_urls`, `last_verified: <date>`, a `notes` line stating the proof level reached); `docs/how-to/configure-ide.md` (tier table, one paragraph for the path); `docs/how-to/install.md` §5 host list; `docs/README.md` host sentence; `scripts/README.md` row for any new script. Add `workspace/ISSUES.md` rows only for defects you find (next ids BUG-075, GAP-059). Update `workspace/PLANNING.md` §2.3 (release table) and §3.7 when you publish. Do **not** put in the release notes any host-works claim above the proof level you reached.

## 5. Cross-cutting contracts every adapter must keep

These are what the existing adapters (Hermes, Cline, Zed, Continue) already do. Copy the pattern; do not invent a new one.

1. **Detect first, write only where the host exists.** An absent host creates no file and no folder.
2. **Own exactly one entry.** Never replace a user's `elefante` entry. Refresh only an entry whose manifest fingerprint still matches. `adopt_legacy` (customer scope) may replace only an entry that `is_elefante_runtime_entry` recognises (args contain `src.mcp.server` or `src.mcp.stdio_bridge`).
3. **Record ownership** in `~/.elefante/install-manifest.json` through `install_manifest.py`: JSON hosts use `record_emitted_json_entry`, text blocks `record_emitted_text_block`, CLI hosts `record_host_command(get, add, remove, output)`. Uninstall (`scripts/lifecycle/uninstall_elefante.py`) removes only what still matches.
4. **Atomic writes** with `write_json_atomically` / `write_text_atomically`.
5. **Provenance:** set `ELEFANTE_CLIENT_TOOL=<host id>` in the bridge environment, or the header `X-Elefante-Client-Tool` for HTTP. The daemon stores it as `metadata.elefante_source.tool` on writes (`src/mcp/server.py:922`, truncated at 128 characters) and falls back to the MCP client name, then `unknown-http` or `unknown-stdio`.
6. **Bridge, not direct server:** register `-m src.mcp.stdio_bridge` with `ELEFANTE_DAEMON_URL=http://127.0.0.1:8765/mcp/`. Never register `src.mcp.server` (it opens the databases itself; two writers collide). Use HTTP only where W3 says so.
7. **Never claim more than you proved.** In the manifest `notes`, the docs and the CHANGELOG, name the proof level (P1, P2, P3) each host reached.

## 6. Order of work, branches, and pull requests

One PR per row. Each PR: tests pass, CHANGELOG `[Unreleased]` line, docs and manifest rows for that host, full suite green, CI green.

| # | Branch | Contents | Depends on |
|---|---|---|---|
| 1 | `feat/host-grok` | W1 and the W5 label fix for Codex | none |
| 2 | `feat/host-pi` | W2 | none |
| 3 | `feat/host-deepseek-harness` | W3 including the `install_manifest` extension | none |
| 4 | `docs/host-manual-paths` | W4 | none |
| 5 | `docs/host-live-proof` | W6 results go in `workspace/PLANNING.md` §6.5 | 1 to 3 merged |
| 6 | `release/vX.Y.Z` | version bump and release, only after the owner approves | all |

After each merge: `git fetch; git checkout main; git merge --ff-only origin/main`. `main` has no branch protection; do not merge with a red check. Pushing workflow files needs SSH (rule 2).

**Release:** follow `docs/how-to/close-a-feature.md` and the PR #48 pattern: stage the changes, run `python scripts/ci/bump_version.py X.Y.Z`, then `--sync-release-docs`, add `.github/release-requests/vX.Y.Z` (copy the shape of the `v2.17.0` file: Authorized date, Purpose, Source changes, Publication requirements), merge the release PR, and `authorize-release.yml` tags it. `scripts/ci/advise_version_bump.py` reads **staged** changes only and cannot classify a branch. This plan proposes **2.18.0** (new hosts, changed host list); the owner decides.

## 7. Verification commands

```
# unit tests for what you touched
T=$(mktemp -d); HOME=$T ELEFANTE_DATA_DIR=$T/data ELEFANTE_CONFIG_PATH=$PWD/config.yaml \
  /tmp/ef-venv/bin/python -m pytest tests/test_install_setup.py tests/test_additional_host_adapters.py \
  tests/test_installer_gui.py tests/test_developer_routing.py tests/test_verified_recovery.py -q -p no:cacheprovider
# whole suite, baseline 1258 passed
HOME=$T ELEFANTE_DATA_DIR=$T/data ELEFANTE_CONFIG_PATH=$PWD/config.yaml /tmp/ef-venv/bin/python -m pytest tests -q -p no:cacheprovider
# Swift syntax
( cd scripts/ci && swiftc -parse-as-library -typecheck installer_app.swift )
# whitespace
git diff --check
```

Three tests catch a forgotten place when you add a host id to `SUPPORTED_HOSTS`:
- `tests/test_installer_gui.py:249` requires `id: "<id>"` in `installer_app.swift`.
- `tests/test_developer_routing.py:526` requires a manifest row with status `compatible` or `partial`.
- `tests/test_host_event_adapters.py` requires the id in `src/integrations/event_adapters.py` `HOST_FAMILY_BY_ID`.

**Scratch daemon (verified to work, 2026-12-19):** `cd <repo>; HOME=$S ELEFANTE_DATA_DIR=$S/data ELEFANTE_CONFIG_PATH=$PWD/config.yaml PYTHONPATH=$PWD /tmp/ef-venv/bin/python -m src.mcp.daemon`. `curl http://127.0.0.1:8765/health` answered `{"status":"ok","service":"elefante-daemon","transport":"streamable-http"}` after about 4 seconds. An MCP client over `streamablehttp_client("http://127.0.0.1:8765/mcp/", headers={"X-Elefante-Client-Tool": "x"})` listed **18 tools**, and `elefante-Recall` returned `status: no_match`. The daemon's stderr then held `Processing request of type CallToolRequest`. To prove a host connected, look in that stderr for `InitializeRequest`, `ListToolsRequest` or `CallToolRequest` lines timed after you opened the host. The first memory write downloads the embedding model (about 0.2 GB) unless `ELEFANTE_MODEL_CACHE_DIR` already holds it.

**Provenance proof (needs one write):** call `elefante-Memory` with `action=add` against the **scratch** daemon only, then read the stored record's `metadata.elefante_source.tool`. Do it once per host you can drive; it proves the host id reaches the daemon. Never write to a real memory store.

## 8. Known issues you may find (record them; do not fix silently)

1. `configure_json_mcp` writes the Cursor entry with `command/args/env/cwd/disabled` and no `type`; Grok Build's docs mark `type` required for stdio. Unverified against a live host. If you confirm it, record it as GAP-059.
2. The Kiro docs list `command, args, env, disabled, autoApprove, disabledTools, requestTimeout` and no `cwd`; our Kiro entry includes `cwd`. Unverified whether Kiro rejects it.
3. `src/desktop.py` still writes the deprecated VS Code mcp.json (GAP-058).
4. The CHANGELOG `[2.16.0]` entry omits the security updates (they are in the GitHub release body only).
5. Windows and Linux paths for Hermes, Cline, Antigravity, Pi, Grok and DeepSeek Harness are untested.

## 9. v3 (the Director): where it connects, and what is unknown

Out of scope for 2.18. Recorded so this plan and v3 do not diverge. The idea: when an agent stops, Elefante recalls how the owner answered similar stops and replies only for action types the owner has approved. It needs a way to resume a stopped agent in each host:

| Host | Mechanism | Evidence |
|---|---|---|
| Claude Code | Stop hook returns `decision: block` with a `reason`; input has `last_assistant_message` and `stop_hook_active` | D docs |
| Pi | extension event `agent_before_settle` returns `continue: true` with added entries | D docs |
| Hermes | `pre_verify`, only after turns that edited files | T spike branch `spike/hermes-pre-verify` (one model, CLI 1.0.2) |
| DeepSeek Harness | goal rounds (`dsh-goal-round-driver`) and optional `dsh-session-auto-resume` (resumes sessions cut off by a restart). Neither is a stop hook; none was found. | S asar READMEs |
| Cline | `agent_end` exists and appears fire-and-forget | S bundle only; UNKNOWN |
| VS Code Copilot, Antigravity, Grok, Kiro, Zed | not checked | UNKNOWN |

The reply memory, its approval counts and the action-class gate have no written spec in this repository yet. Writing `workspace/proposals/director-reply.md` is the first v3 task. Until then, do not build any of it.

## 10. Reporting back

Add to `workspace/PLANNING.md` §2.3 a table of every host: installer id, proof level reached (P1/P2/P3 or "not exercised"), the evidence (command and output line), and what was not checked. Report to the owner: PR numbers, test counts against the 1258 baseline, files changed per host, hash equality of every restored real config, and anything in §8 you confirmed. If a host cannot reach P1, keep it **guide only** and say so; do not ship an adapter you could not test.

## 11. Definition of done

- W1 to W5 merged to `main`, CI green on each merge commit.
- Every new host has an adapter with tests, a Swift entry, a manifest row, docs and a CHANGELOG line.
- W6 was either done with the owner's go-ahead and every real file restored (hash equal), or explicitly deferred with the reason.
- `git status` is clean, no stray branches you created, nothing on ports 8765 or 8000, and `~/.elefante` is absent unless the owner installed Elefante.
