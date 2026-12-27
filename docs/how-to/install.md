# Install Elefante

Use the platform archive from the
[latest published GitHub release](https://github.com/ElefanteAI/elefante/releases/latest).
This is the supported customer path.

## Requirements

- macOS, Windows, or Linux
- Python 3.11, 3.12, or 3.13 if already installed; when none is available,
  setup downloads a private Python 3.12 (internet required)
- at least 2 GB of free disk space (the install itself uses about 0.6 GB)
- internet access while the locked runtime dependencies are installed

Git, Node.js, and a source checkout are not required. The dashboard build is
already included.

## 1. Download and verify

Download `SHA256SUMS` and the matching universal installer:

- `elefante-installer-macOS.zip`
- `elefante-installer-Windows.zip`
- `elefante-installer-Linux.zip`

Verify the archive before opening it:

```bash
# macOS
shasum -a 256 -c SHA256SUMS --ignore-missing

# Linux
sha256sum -c SHA256SUMS --ignore-missing
```

On Windows PowerShell, compare:

```powershell
Get-FileHash .\elefante-installer-Windows.zip -Algorithm SHA256
```

with the matching line in `SHA256SUMS`.

ZIP installers are the universal release contract. A signed/notarized macOS DMG
or Authenticode-verified Windows EXE may also appear when platform credential
gates succeed. Elefante never publishes an unsigned native package as though it
were signed.

## 2. Run the installer

Extract the ZIP first. Do not run a launcher from inside the archive.

- **macOS:** open `Install Elefante.command`. If macOS asks for confirmation,
  Control-click it, choose **Open**, then choose **Open** again.
- **Windows:** open `Install Elefante.bat`.
- **Linux:** run `chmod +x install.sh && ./install.sh`.

The installer creates one stable customer runtime, one durable data root, and
one Elefante-managed backup location:

| Platform | Runtime | Data | Backups |
|---|---|---|---|
| macOS/Linux | `~/.elefante/app/current` | `~/.elefante/data` | `~/.elefante/backups` |
| Windows | `%LOCALAPPDATA%\Elefante\app\current` | `%USERPROFILE%\.elefante\data` | `%USERPROFILE%\.elefante\backups` |

Setup displays this location and uses it for backup, restore, and health proof.

One loopback-only daemon owns SQLite and Kuzu. Hosts that require stdio use a
storage-free bridge; they do not open either database.

## 3. Choose a project and connect agents

Choose existing folders that represent a body of work—for example, a repository
or project workspace. Do not choose your home folder, the `Documents` folder
itself, or Elefante's own data folder.

The folder is a boundary, not an import source. Elefante does not scan or change
project files, and it does not automatically import past sessions. Do not store
passwords, API keys, access tokens, hidden reasoning, or full transcripts as
durable memories. Optional ingestion is opt-in and stays inside the same
boundary.

No host is required. Setup lists the agent hosts it finds and connects only the
ones you select; rerun the same installer later to add another. Released
adapters: VS Code, Cursor, Kiro, Gemini CLI, Claude Code, Codex, OpenClaw, Zed,
and Continue. Preview: Cline, Hermes Agent, Grok CLI, Pi, DeepSeek Harness,
IBM Bob, and Antigravity. See
[Configure a host](configure-ide.md) for tiers, exact behavior, and manual
fallback.

Each selected folder gets an isolated scope. Search, edits, and default Recall
stay inside it. The DSH developer-preview plugin explicitly opts into
meaning-first Recall, so a relevant memory from another project or an
unregistered workspace can still be recalled there; approved DSH Remember
transparently registers its workspace. A fresh installation requires at least
one project; an existing upgrade can remain in compatibility mode until older
unassigned memories are reviewed in Elefante Home. Once strict mode is chosen,
missing or invalid isolation evidence fails closed for writes and default
Recall. An installer failure restores the previous project registry and Home
snapshot.

## 4. Verify the installation

The installer has already proved the connection with generated disposable
content. Restart the IDE or agent host, then begin with a real project decision:

```text
Remember that this project's release owner is the founder.
```

In a later session, ask who owns the release.

Ask your connected agent to open Elefante Home and use the browser window it
opens. A bare `localhost:8000` visit is read-only; action buttons stay disabled.
Use Home only on a single-user host and never expose either local port: its
snapshot API is loopback-only, not user-authenticated. Live controls require
the short-lived grant from the authenticated agent launch.

If the host does not answer correctly, run the read-only doctor:

```bash
# macOS/Linux
~/.elefante/app/current/.venv/bin/python \
  ~/.elefante/app/current/scripts/lifecycle/doctor.py --json
```

```powershell
# Windows PowerShell
& "$env:LOCALAPPDATA\Elefante\app\current\.venv\Scripts\python.exe" `
  "$env:LOCALAPPDATA\Elefante\app\current\scripts\lifecycle\doctor.py" --json
```

A healthy customer candidate reports `ready=true`, `customer_ready=true`, a
matching build identity, a healthy loopback daemon, a verified agent connection,
and a working Recall path. An unselected host is listed but never fails
readiness. `doctor` is read-only: it does not start services, rewrite host
configuration, migrate data, or repair the installation.

## 5. If installation fails

Read the files printed by the installer in this order:

1. `.elefante-install-summary.txt` — final verdict and failed stage
2. `.elefante-install-status.txt` — latest pipeline state
3. `.elefante-install.log` — detailed trace

For a release install, they live in the stable runtime root. Do not delete the
data root, edit host JSON by guesswork, remove Kuzu lock files, or factory-reset
as a first response.

Common blockers:

- **Unsupported Python:** install Python 3.11–3.13 or allow setup to fetch its
  private Python 3.12, then rerun.
- **Host not connected:** close the host, rerun the installer, then restart the
  host.
- **User-managed `elefante` entry:** the installer preserves it and reports a
  conflict instead of overwriting it.
- **Daemon unhealthy:** follow [Restart Elefante](restart.md), then rerun
  `doctor`.
- **Kuzu ownership or lock error:** follow
  [Kuzu troubleshooting](kuzu-troubleshooting.md).
- **Build identity mismatch:** reinstall the archive that matches the installed
  build; do not edit identity files manually.

### Create a privacy-safe support report

In Elefante Home, open **Recover → Support report**. Review the complete
**Included** and **Never included** lists, confirm, and download the verified
ZIP. Elefante creates it locally and does not send it anywhere.

The report contains product/build identity, OS and Python version, agent and
Recall readiness, diagnostic codes, backup validity counts, and bounded
lifecycle receipts. It does not contain memory content, project names or paths,
prompts, questions, answers, transcripts, credentials, environment values, host
configuration contents, or logs. Do not substitute an unreviewed log or
environment dump. If Home cannot run, preserve the installation and use the
official-package support fallback once available; do not copy the durable data
root.

## 6. Repair, upgrade, and uninstall

Rerunning the same installer repairs the runtime and preserves the durable data
root. A host is connected only when you select it; rerunning is how you add one
later.

Fresh installations use SQLite vectors plus Kuzu. Explicit paths in `config.yaml`
remain authoritative. Legacy ChromaDB is support-only and is never migrated or
deleted silently.

The installer-owned lifecycle uninstaller can detach only unchanged
installer-owned service definitions, host entries, and Recall guidance. It
preserves the app and data and is not a complete product uninstall.

The official-package uninstall flow owns complete uninstall from outside the
installed app. Use the package that exactly matches the installed build:

- macOS: open `Uninstall Elefante.command`;
- Windows: open `Uninstall Elefante.bat`;
- Linux: run `chmod +x uninstall.sh && ./uninstall.sh`.

The package shows the exact impact and requires you to type `UNINSTALL`. It
stops Elefante, creates and verifies a restorable backup, removes the app and
only unchanged Elefante-owned connections, checks that memory data did not
change, and writes a private receipt. Modified or unverified configuration is
preserved; the durable data root is never deleted.

A later matching install reattaches the preserved data root. Stale plans,
changed data, mismatched packages, unsafe paths, failed backups, or unverified
removal fail closed or direct you to a privacy-safe support report.

Stop the daemon before copying, importing, or restoring durable data. CSV is an
analysis export. JSON supports additive memory migration but omits graph
topology and is not a full backup. Use [Backup and rollback](rollback.md) for the
checksummed binary path.

<details>
<summary>For contributors: automation, build identity, and release checks</summary>

For contributors: headless setup can select projects directly:

```bash
./.venv/bin/python scripts/setup/install.py \
  --project "Elefante=/absolute/path/to/elefante" \
  --project-mode strict
```

Repeat `--project NAME=ABSOLUTE_PATH` for more folders. Paths must be absolute,
exist, and not be the filesystem root or home directory. Clean customer setups
require at least one project and strict isolation; clean developer setups opt
in with `--project-mode strict`. Upgrades do not accept project changes here.

The archive, installed payload, ownership manifest, and `doctor` report must
agree on semantic version, clean source commit, and channel (`candidate` or
`release`); missing, legacy, dirty, or mismatched builds are not customer-ready.
The release workflow proves install, data-preserving uninstall, reinstall, and
recovery with the same project identities. See
[`scripts/README.md`](../../scripts/README.md) for installer internals and
[CONTRIBUTING.md](../../CONTRIBUTING.md) for development rules.

</details>
