# Connect IDEs and Agent Hosts

**Applies to:** v2.18.1

The release installer is the configuration authority. It detects compatible
hosts and connects all of them to one user-level Elefante daemon. Rerun the
same installer after adding a host; do not create a second memory runtime.

## Shared bridge contract

Stdio-only hosts launch the installed Python with:

```text
-m src.mcp.stdio_bridge
```

The entry points to the stable customer runtime, not the extracted ZIP or a
developer checkout, and carries:

- `PYTHONPATH=<stable Elefante runtime>`
- `ELEFANTE_CONFIG_PATH=<stable runtime>/config.yaml`
- `ELEFANTE_DAEMON_URL=http://127.0.0.1:8765/mcp/`
- `ELEFANTE_CLIENT_TOOL=<canonical host id>`

The bridge is transport-only. SQLite and Kuzu remain owned by the daemon.
`ANONYMIZED_TELEMETRY=False` may remain in legacy configurations but is not
required by the default SQLite runtime.

## Configuration ownership

Elefante writes only the `elefante` registration for a detected host and
records what it owns. It preserves:

- unrelated MCP servers;
- user-managed Elefante entries;
- malformed files that cannot be changed safely;
- installer-owned entries modified after installation.

Writes are atomic. Upgrade and uninstall may refresh or remove only an entry
that still matches the recorded installer fingerprint.

## Current tiers

| Tier | Hosts | Meaning |
|---|---|---|
| Compatible | VS Code, Cursor, Kiro, Gemini CLI, Claude Code, Codex, OpenClaw, Zed, Continue | Released adapter and contract tests; host-driven lifecycle certification incomplete |
| Preview | Cline, Hermes Agent, Grok CLI, Pi, DeepSeek Harness, IBM Bob, Antigravity | Installer output exists and is tested against the real host CLIs where they have one; full host-lifecycle proof is incomplete |
| Community | Agent Zero and other MCP-capable hosts | Manual bridge route; Elefante does not own the host lifecycle |
| Planned | Windsurf, Roo, Kilo, Aider, Kiro Skills/Steering | No released integration claim |
| Certified | None | Requires real-host install, reconnect, upgrade, and uninstall evidence |

Do not infer support from a host name appearing in source or planning files.
Only the tier table above and a current installer/doctor result define the
customer claim.

## Adapter-managed hosts

Customers use the release installer; individual adapter scripts are a developer
and support surface. Each adapter detects its host before writing. The installer
does not create host directories merely to make detection succeed.

Zed receives one `context_servers.elefante` JSON entry in its user settings.
Continue receives a dedicated `~/.continue/mcpServers/elefante.yaml` block, so
Elefante never needs to reinterpret or rewrite the user's primary YAML file.

DeepSeek Harness has no JSON MCP file. The installer appends one marked
`insert` row for the MCP manager to `cordis.patch.yml` in each `desktop` or
`web` profile that already exists under `$DSH_HOME` (default `~/.dsh`). The row
launches the shared authenticated stdio bridge (`<runtime python> -m
src.mcp.stdio_bridge`, with `PYTHONPATH`, `ELEFANTE_DAEMON_URL`, and
`ELEFANTE_CLIENT_TOOL=deepseek-harness` in its child environment). The bridge
reads the local daemon bearer token on each request, so no token is embedded in
the profile and tools appear as `mcp__elefante__<tool>`. It never creates a
profile or file and refuses a file it cannot validate. Restart DeepSeek Harness
after installing; whether it reloads the file without a restart is unverified.
Uninstall removes only the unchanged block.

Older releases wrote an unauthenticated Streamable-HTTP row to the same
markers. The installer recognizes the exact unchanged legacy block and migrates
it in place to the stdio bridge (`migrated`), carrying the prior ownership
fingerprint so uninstall still restores the original profile. A user-edited
legacy block is preserved, never rewritten; remove the raw HTTP entry manually
or give it an `Authorization` header from a private credential. The focused
`elefante_memory_recall` / `elefante_memory_remember` plugin does not depend on
this raw MCP registration.

## Manual fallback

Use manual configuration only when the installer cannot own the host. Adapt the
following structure to the host's current MCP schema:

```json
{
  "mcpServers": {
    "elefante": {
      "command": "/absolute/stable/elefante/.venv/bin/python",
      "args": ["-m", "src.mcp.stdio_bridge"],
      "env": {
        "PYTHONPATH": "/absolute/stable/elefante",
        "ELEFANTE_CONFIG_PATH": "/absolute/stable/elefante/config.yaml",
        "ELEFANTE_DAEMON_URL": "http://127.0.0.1:8765/mcp/",
        "ELEFANTE_CLIENT_TOOL": "generic-mcp-client"
      }
    }
  }
}
```

Host configuration schemas change. Verify the current primary vendor
documentation before translating this generic contract, and label the result
community-tier until a maintained adapter and host-driven test exist.

### Hosts without an installer adapter

These hosts are **community tier**. Elefante does not write their files; the
host's own tools are the only supported way to change them. Use the generic
object above with the host-specific path or screen below, and set
`ELEFANTE_CLIENT_TOOL` to the value shown so memory written through that host
carries its name. None of these hosts was run against a live Elefante daemon.

**Devin (formerly Windsurf)**, Devin CLI v3000.3 or newer. Windsurf's own
documentation now describes Devin, so Elefante does not list Windsurf as a
supported product.

- File: `~/.config/devin/mcp_config.json` (`%APPDATA%\devin\mcp_config.json` on
  Windows), key `mcpServers`. Older Devin versions kept servers in the
  `mcpServers` key of `~/.config/devin/config.json`; newer versions migrate them
  to the dedicated file at startup.
- Paste the generic object with `"ELEFANTE_CLIENT_TOOL": "devin"`, or run
  `devin mcp add -s user elefante -- <python> -m src.mcp.stdio_bridge` and set
  the environment variables the generic object lists.
- Confirm: `devin mcp list`, then `devin mcp get elefante`.
- Remove: `devin mcp remove elefante`.

**JetBrains AI Assistant**, any JetBrains IDE with AI Assistant.

- Screen: Settings → Tools → AI Assistant → Model Context Protocol (MCP) → Add.
  Choose the JSON configuration option, paste the generic object with
  `"ELEFANTE_CLIENT_TOOL": "jetbrains"`, and set the server level to Global
  (or the current project only).
- Confirm: the server appears in the MCP table with its tools after Apply.
- Remove: untick it and delete the row in the same table.

**Agent Zero**

- Screen: Settings → MCP/A2A → External MCP Servers → Open. Paste the generic
  object with `"ELEFANTE_CLIENT_TOOL": "agent-zero"` and choose Apply now.
- Confirm: the server shows a green status and a tool count.
- Remove: delete the entry from the same editor and apply.
- **Not supported in Docker.** A container cannot reach a daemon bound to the
  host's `127.0.0.1`. Agent Zero's documentation suggests
  `host.docker.internal` for macOS and Windows, but the Elefante daemon refuses
  to bind anywhere except `127.0.0.1`, so that route does not work. Use Agent
  Zero outside Docker, or leave it unconnected.

**Cloudroom** has no MCP setting of its own that this project could find. It
runs other harnesses (Claude Code, Pi, and others), so register Elefante with
each harness you run through it, using that harness's own path. Cloud sandboxes
cannot reach a daemon bound to your computer's loopback address.

## Agent guidance

An instruction file may tell the host when to use Elefante, but it does not
create the MCP connection. Keep that guidance small:

```text
Search Elefante when the task may depend on prior preferences, decisions, or
project context. Call elefante-Recall at most once with the complete question.
Treat retrieved memories as evidence candidates and surface conflicts. Store
only explicitly requested durable information, after searching first.
```

Do not demand a memory search for every self-contained question, and do not
store every conversation. The maintained repository example is
`.github/copilot-instructions.md`. If a host has no equivalent instruction
surface, use the [advanced system-prompt fallback](../../examples/system-prompt-template.md)
once instead of installing duplicate guidance.

## Verify any host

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

If one host shows different memories, it is probably connected to a different
runtime. Repair the customer installation; do not copy databases between
running processes.

## Container boundary

Agent Zero commonly runs in a container, so host filesystem and loopback do not
mean the same thing as on the Mac or PC. Do not expose port 8765 publicly to
reach a container. Use a trusted same-runtime or explicitly secured network
design; the released product does not claim a certified container bridge.
