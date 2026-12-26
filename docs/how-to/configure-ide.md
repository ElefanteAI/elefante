# Connect IDEs and Agent Hosts

**Applies to:** v2.18.1

The release installer is the configuration authority. It detects compatible
hosts and connects only the ones you select to one user-level Elefante daemon.
Rerun the same installer after adding a host; do not create a second memory
runtime.

## Verify a host

1. Confirm daemon health:

   ```bash
   curl --fail http://127.0.0.1:8765/health
   ```

2. Restart the host.
3. Confirm it lists Elefante's 18 tools and 2 prompts. With the optional
   [DSH focused plugin](../../packages/dsh-plugin/README.md) active, DSH instead
   exposes `elefante_memory_recall` and `elefante_memory_remember` while the raw
   MCP namespace is hidden.
4. Call `elefante-System(action="status")`.
5. Ask one real question that needs a known memory, run `elefante-Recall` once,
   and inspect the selected context or explicit abstention.

If one host shows different memories from another, it is probably connected to
a different runtime. Repair the customer installation; do not copy databases
between running processes.

## Supported hosts

| Tier | Hosts | Meaning |
|---|---|---|
| Compatible | VS Code, Cursor, Kiro, Gemini CLI, Claude Code, Codex, OpenClaw, Zed, Continue | Released adapter and contract tests; host-driven lifecycle certification incomplete |
| Preview | Cline, Hermes Agent, Grok CLI, Pi, DeepSeek Harness, IBM Bob, Antigravity | Installer support exists and is tested against real host CLIs where available; full host-lifecycle proof is incomplete |
| Community | Agent Zero and other MCP-capable hosts | Manual bridge route; Elefante does not own the host lifecycle |
| Planned | Windsurf, Roo, Kilo, Aider, Kiro Skills/Steering | No released integration claim |
| Certified | None | Requires real-host install, reconnect, upgrade, and uninstall evidence |

Only this table and a current installer or `doctor` result define the customer
claim. A host name in source or planning files does not imply support.

## What the installer changes

Elefante writes only the `elefante` registration for a detected host and
records what it owns. It preserves unrelated MCP servers, user-managed Elefante
entries, malformed files, and installer-owned entries modified after
installation. Writes are atomic; upgrade and uninstall refresh or remove only an
entry that still matches the recorded installer fingerprint.

Zed receives one `context_servers.elefante` JSON entry in its user settings.
Continue receives a dedicated `~/.continue/mcpServers/elefante.yaml` block, so
Elefante never rewrites the user's primary YAML file.

DeepSeek Harness has no JSON MCP file. The installer appends one marked
`insert` row to `cordis.patch.yml` in each existing `desktop` or `web` profile
under `$DSH_HOME` (default `~/.dsh`); it never creates a profile or file.
Restart DeepSeek Harness after installing. Legacy raw HTTP entries and bridge
details are covered under [Advanced bridge details](#advanced-bridge-details).

## Agent guidance

An instruction file may tell the host when to use Elefante, but it does not
create the MCP connection. Keep it small:

```text
Search Elefante when the task may depend on prior preferences, decisions, or
project context. Call Elefante Recall at most once with the complete question.
Treat retrieved memories as evidence candidates and surface conflicts. Store
only explicitly requested durable information, after searching first.
```

Do not demand a memory search for every self-contained question, and do not
store every conversation. The maintained repository example is
`.github/copilot-instructions.md`. If a host has no equivalent instruction
surface, use the [advanced system-prompt fallback](../../examples/system-prompt-template.md)
once instead of installing duplicate guidance.

## Manual and community setup

Use manual configuration only when the installer cannot own the host. The
installed runtime root is `~/.elefante/app/current` on macOS/Linux and
`%LOCALAPPDATA%\Elefante\app\current` on Windows; use the absolute path (most
hosts do not expand `~`, and Windows uses `.venv\Scripts\python.exe`). Replace
`<RUNTIME>` below with that path and adapt the structure to the host's current
MCP schema:

```json
{
  "mcpServers": {
    "elefante": {
      "command": "<RUNTIME>/.venv/bin/python",
      "args": ["-m", "src.mcp.stdio_bridge"],
      "env": {
        "PYTHONPATH": "<RUNTIME>",
        "ELEFANTE_CONFIG_PATH": "<RUNTIME>/config.yaml",
        "ELEFANTE_DAEMON_URL": "http://127.0.0.1:8765/mcp/",
        "ELEFANTE_CLIENT_TOOL": "generic-mcp-client"
      }
    }
  }
}
```

Host configuration schemas change. Verify the current vendor documentation
before translating this generic contract, and label the result community-tier
until a maintained adapter and host-driven test exist.

### Hosts without an installer adapter

These hosts are **community tier**. Elefante does not write their files; the
host's own tools are the only supported way to change them. Use the generic
object above, set `ELEFANTE_CLIENT_TOOL` to the value below, and note that none
of these paths was run against a live Elefante daemon.

**Devin (formerly Windsurf)**, Devin CLI v3000.3 or newer. Windsurf's own
documentation now describes Devin, so Elefante does not list Windsurf as a
supported product.

- File: `~/.config/devin/mcp_config.json` (`%APPDATA%\devin\mcp_config.json` on
  Windows), key `mcpServers`. Older Devin versions kept servers under
  `mcpServers` in `~/.config/devin/config.json`; newer versions migrate them at
  startup.
- Paste the generic object with `"ELEFANTE_CLIENT_TOOL": "devin"`, or run
  `devin mcp add -s user elefante -- <python> -m src.mcp.stdio_bridge` and set
  the environment variables the object lists.
- Confirm: `devin mcp list`, then `devin mcp get elefante`. Remove:
  `devin mcp remove elefante`.

**JetBrains AI Assistant**, any JetBrains IDE with AI Assistant.

- Settings → Tools → AI Assistant → Model Context Protocol (MCP) → Add. Choose
  the JSON configuration option, paste the generic object with
  `"ELEFANTE_CLIENT_TOOL": "jetbrains"`, and set the server level to Global (or
  the current project only).
- Confirm: the server appears in the MCP table with its tools after Apply.
  Remove: untick it and delete the row there.

**Agent Zero**

- Settings → MCP/A2A → External MCP Servers → Open. Paste the generic object
  with `"ELEFANTE_CLIENT_TOOL": "agent-zero"` and choose Apply now.
- Confirm: the server shows a green status and tool count. Remove: delete the
  entry in the same editor and apply.
- **Not supported in Docker.** A container cannot reach a daemon bound to the
  host's `127.0.0.1`. Agent Zero's documentation suggests
  `host.docker.internal` for macOS and Windows, but the Elefante daemon refuses
  to bind anywhere except `127.0.0.1`, so that route does not work. Use Agent
  Zero outside Docker or leave it unconnected.

**Cloudroom** has no MCP setting of its own that this project could find. It
runs other harnesses (Claude Code, Pi, and others), so register Elefante with
each harness you run through it. Cloud sandboxes cannot reach a daemon bound to
your computer's loopback address.

Never expose port 8765 publicly. The daemon has no public-network
authentication contract.

## Advanced bridge details

Stdio-only hosts launch the installed Python with
`-m src.mcp.stdio_bridge` and these environment variables:

- `PYTHONPATH=<stable runtime root>`
- `ELEFANTE_CONFIG_PATH=<stable runtime root>/config.yaml`
- `ELEFANTE_DAEMON_URL=http://127.0.0.1:8765/mcp/`
- `ELEFANTE_CLIENT_TOOL=<canonical host id>`

The bridge is transport-only: SQLite and Kuzu remain owned by the daemon. It
reads the local daemon bearer token per request and is never given a token in
the profile. `ANONYMIZED_TELEMETRY=False` may remain in legacy configurations
but is not required by the default SQLite runtime.

DeepSeek Harness tools appear as `mcp__elefante__<tool>`. Older releases wrote
an unauthenticated Streamable-HTTP row to the same markers. The installer
recognizes the exact unchanged legacy block and migrates it in place to the
stdio bridge (`migrated`); a user-edited legacy block is preserved, never
rewritten. Remove a raw HTTP entry manually or give it an `Authorization` header
from a private credential. The focused plugin tools do not depend on this raw
MCP registration.
