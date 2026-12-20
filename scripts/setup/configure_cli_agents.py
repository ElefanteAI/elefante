"""Register Elefante's stdio bridge with supported local agent CLIs."""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from collections.abc import Iterable
from pathlib import Path
from typing import Callable

# Setup adapters are both executable scripts and importable installer helpers.
# Make their sibling ownership module available in either invocation mode.
_SETUP_DIR = str(Path(__file__).resolve().parent)
if _SETUP_DIR not in sys.path:
    sys.path.insert(0, _SETUP_DIR)

from install_manifest import (  # noqa: E402
    emitted_text_block_recorded,
    is_elefante_runtime_entry,
    is_unchanged_emitted_text_block,
    matching_host_add_command,
    record_emitted_text_block,
    record_host_command,
    write_text_atomically,
)
from host_selection import (  # noqa: E402
    application_roots,
    host_executable,
)


DAEMON_URL = "http://127.0.0.1:8765/mcp/"
CODEX_GUIDANCE_START = "<!-- ELEFANTE MANAGED RECALL START -->"
CODEX_GUIDANCE_END = "<!-- ELEFANTE MANAGED RECALL END -->"
CODEX_GUIDANCE_SURFACE = "codex-recall-routing"
CODEX_GUIDANCE_BLOCK = f"""{CODEX_GUIDANCE_START}
## Elefante memory

- Before answering a question that may depend on stored preferences, prior decisions, or project context, call `elefante-Recall` at most once with the complete question. Skip it for a self-contained question.
- Treat `no_match`, `blocked`, and `unavailable` as terminal for that answer: do not retry or broaden retrieval. One exception: a `blocked` result that asks for `workspace=` is answered with one more call that passes the absolute project folder. Continue from current evidence or say that prior context is unavailable; never invent it.
- When the user explicitly asks Elefante to remember something across sessions or declares a project decision canonical or non-negotiable, first call `elefante-Memory` with `action="search"` for the exact concept. Update an equivalent memory only when the user is correcting it; otherwise add one concise durable record with `invocation_mode="user_directed"`.
- Leave `scope` unset unless the user or current host provides an exact project, workspace, or task identifier; never put descriptive prose in `scope`. Prefer ranked delivery when relevant paraphrases should work. Use `injection_policy="triggered"` only when literal trigger phrases are intentionally required; never choose it merely to pass one verification question. Set `user_locked=true` or permanent retention only when the user explicitly requests that protection.
- After a successful write, call `elefante-Recall` with one likely future question. A stored receipt is not proof that the memory is deliverable. Never infer a memory request from ordinary conversation, and never store passwords, API keys, access tokens, or other secrets. Report the actual write and verification results.
{CODEX_GUIDANCE_END}"""
Runner = Callable[..., subprocess.CompletedProcess[str]]

# Grok has no per-server `get`. This stdlib-only snippet is the fingerprint
# command the manifest stores: it asks Grok for every server, keeps only the
# user-scope entry named `elefante`, and prints it as canonical JSON. Exit 1
# means "absent"; exit 2 means "could not read the list", which must never be
# treated as absent because `grok mcp add` overwrites a same-named entry
# without asking. It runs from the home folder so a project-scope entry of the
# same name (which replaces the user one inside that project) cannot hide or
# imitate ours. Inline, so it still works at uninstall.
GROK_GET_SNIPPET = (
    "import json,os,subprocess,sys\n"
    "try:r=subprocess.run([sys.argv[1],'mcp','list','--json'],capture_output=True,"
    "text=True,cwd=os.path.expanduser('~'),timeout=30)\n"
    "except (OSError,subprocess.SubprocessError):sys.exit(2)\n"
    "if r.returncode:sys.exit(2)\n"
    "try:d=json.loads(r.stdout)\n"
    "except ValueError:sys.exit(2)\n"
    "if not isinstance(d,list):sys.exit(2)\n"
    "e=[x for x in d if isinstance(x,dict) and x.get('name')=='elefante' "
    "and x.get('scope')=='user']\n"
    "if not e:sys.exit(1)\n"
    "if len(e)>1:sys.exit(2)\n"
    "print(json.dumps(e[0],sort_keys=True))\n"
)


def infer_repo_python(elefante_path: Path) -> str:
    candidate = elefante_path / ".venv" / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    return str(candidate) if candidate.exists() else sys.executable


def bridge_environment(elefante_path: Path, tool: str) -> dict[str, str]:
    return {
        "PYTHONPATH": str(elefante_path),
        "ELEFANTE_CONFIG_PATH": str(elefante_path / "config.yaml"),
        "ELEFANTE_DAEMON_URL": DAEMON_URL,
        "ELEFANTE_CLIENT_TOOL": tool,
        "ANONYMIZED_TELEMETRY": "False",
    }


def _codex_guidance_path(codex_home: Path) -> Path:
    """Select the one global guidance file Codex actually reads."""
    override = codex_home / "AGENTS.override.md"
    try:
        if override.exists() and override.read_text(encoding="utf-8").strip():
            return override
    except OSError:
        return override
    return codex_home / "AGENTS.md"


def configure_codex_guidance(
    *,
    codex_home: Path | None = None,
    manifest_home: Path | None = None,
) -> str:
    """Install one reversible Recall/capture rule without owning other guidance."""
    resolved_codex_home = codex_home or Path(
        os.environ.get("CODEX_HOME", str(Path.home() / ".codex"))
    ).expanduser()
    path = _codex_guidance_path(resolved_codex_home)
    created = not path.exists()
    try:
        original = path.read_text(encoding="utf-8") if path.exists() else ""
    except OSError:
        return "failed"

    recorded = emitted_text_block_recorded(
        path,
        CODEX_GUIDANCE_SURFACE,
        CODEX_GUIDANCE_START,
        CODEX_GUIDANCE_END,
        home=manifest_home,
    )
    marker_count = original.count(CODEX_GUIDANCE_START) + original.count(CODEX_GUIDANCE_END)
    if marker_count:
        if marker_count != 2 or not is_unchanged_emitted_text_block(
            path,
            CODEX_GUIDANCE_SURFACE,
            CODEX_GUIDANCE_START,
            CODEX_GUIDANCE_END,
            home=manifest_home,
        ):
            return "preserved"
        start = original.index(CODEX_GUIDANCE_START)
        end = original.index(CODEX_GUIDANCE_END, start) + len(CODEX_GUIDANCE_END)
        current = original[start:end]
        if current == CODEX_GUIDANCE_BLOCK:
            return "already-present"
        updated = original[:start] + CODEX_GUIDANCE_BLOCK + original[end:]
        leading_separator = "\n" if start and original[start - 1:start] == "\n" else ""
        trailing_separator = "\n" if original[end:end + 1] == "\n" else ""
        status = "updated"
    else:
        if recorded:
            # The user removed or changed a previously managed rule. Respect it.
            return "preserved"
        leading_separator = "" if not original else ("\n" if original.endswith("\n") else "\n\n")
        trailing_separator = "\n"
        updated = original + leading_separator + CODEX_GUIDANCE_BLOCK + trailing_separator
        status = "configured"

    try:
        write_text_atomically(path, updated)
        record_emitted_text_block(
            path,
            CODEX_GUIDANCE_SURFACE,
            CODEX_GUIDANCE_START,
            CODEX_GUIDANCE_END,
            created=created,
            leading_separator=leading_separator,
            trailing_separator=trailing_separator,
            home=manifest_home,
        )
    except Exception:
        try:
            if created:
                path.unlink(missing_ok=True)
            else:
                write_text_atomically(path, original)
        except OSError:
            pass
        return "failed"
    return status


def host_commands(host: str, executable: str, elefante_path: Path, python_cmd: str) -> tuple[list[str], list[str], list[str]]:
    """Return host-native get, add, and remove commands for a user registration."""
    tool = {
        "claude-code": "claude-code",
        "codex": "codex",
        "openclaw": "openclaw",
        "hermes": "hermes",
        "grok": "grok",
    }.get(host)
    if tool is None:
        raise ValueError(f"Unsupported CLI host: {host}")
    environment = bridge_environment(elefante_path, tool)
    if host == "grok":
        # `grok mcp add` replaces a same-named entry without asking, so the
        # caller (configure_cli_host) must see `get` succeed first. Both write
        # and remove name the user scope explicitly: never a project's file.
        add = [executable, "mcp", "add", "--scope", "user"]
        for key, value in environment.items():
            add.extend(["--env", f"{key}={value}"])
        add.extend(["elefante", "--", python_cmd, "-m", "src.mcp.stdio_bridge"])
        return (
            [python_cmd, "-c", GROK_GET_SNIPPET, executable],
            add,
            [executable, "mcp", "remove", "elefante", "--scope", "user"],
        )
    if host == "hermes":
        # `hermes mcp add` stops at interactive prompts and cancels without a
        # terminal. `hermes config set/get/unset` is the documented-surface,
        # non-interactive route to the same `mcp_servers` entry; it was
        # verified to round-trip the user's config.yaml byte for byte.
        key = "mcp_servers.elefante"
        entry = {
            "command": python_cmd,
            "args": ["-m", "src.mcp.stdio_bridge"],
            "env": environment,
            "enabled": True,
        }
        return (
            [executable, "config", "get", key],
            [executable, "config", "set", key, json.dumps(entry, sort_keys=True)],
            [executable, "config", "unset", key],
        )
    if host == "claude-code":
        get = [executable, "mcp", "get", "elefante"]
        remove = [executable, "mcp", "remove", "elefante"]
        add = [executable, "mcp", "add", "--scope", "user"]
    elif host == "codex":
        get = [executable, "mcp", "get", "elefante", "--json"]
        remove = [executable, "mcp", "remove", "elefante"]
        add = [executable, "mcp", "add"]
        # The human-oriented command masks environment values. JSON is the
        # host-supported canonical view we fingerprint for safe upgrades.
    elif host == "openclaw":
        # OpenClaw owns its client-side registry. Its JSON show command is the
        # inspection contract, while unset removes exactly one named server.
        get = [executable, "mcp", "show", "elefante", "--json"]
        remove = [executable, "mcp", "unset", "elefante"]
        add = [
            executable,
            "mcp",
            "add",
            "elefante",
            "--command",
            python_cmd,
            "--arg",
            "-m",
            "--arg",
            "src.mcp.stdio_bridge",
            "--cwd",
            str(elefante_path),
        ]
        for key, value in environment.items():
            add.extend(["--env", f"{key}={value}"])
        return get, add, remove
    for key, value in environment.items():
        add.extend(["--env", f"{key}={value}"])
    if host == "claude-code":
        # Claude's CLI needs a non-`--env` option before the server name.
        add.extend(["--transport", "stdio"])
    add.extend(["elefante", "--", python_cmd, "-m", "src.mcp.stdio_bridge"])
    return get, add, remove


def configure_cli_host(
    host: str,
    executable: str,
    elefante_path: Path,
    python_cmd: str,
    *,
    home: Path | None = None,
    runner: Runner = subprocess.run,
    adopt_legacy: bool = False,
    codex_home: Path | None = None,
) -> str:
    """Add or safely refresh one host registration without overwriting user entries."""
    get, add, remove = host_commands(host, executable, elefante_path, python_cmd)
    key = f"{host}:elefante"
    try:
        existing = runner(get, capture_output=True, text=True, check=False)
    except OSError:
        return "unavailable"
    if host == "grok" and existing.returncode not in (0, 1):
        # Grok could not list its servers. Absent and unreadable are different:
        # `grok mcp add` would overwrite a same-named entry without asking.
        return "failed"
    old_add: list[str] | None = None
    if existing.returncode == 0:
        old_add = matching_host_add_command(key, existing.stdout, home=home)
        if old_add is None and adopt_legacy and host == "codex":
            try:
                existing_document = json.loads(existing.stdout)
            except json.JSONDecodeError:
                existing_document = None
            if is_elefante_runtime_entry(existing_document):
                transport = existing_document["transport"]
                command = transport.get("command")
                args = transport.get("args")
                environment = transport.get("env", {})
                if (
                    isinstance(command, str)
                    and isinstance(args, list)
                    and all(isinstance(part, str) for part in args)
                    and isinstance(environment, dict)
                    and all(isinstance(key, str) and isinstance(value, str) for key, value in environment.items())
                ):
                    old_add = [executable, "mcp", "add"]
                    for name, value in environment.items():
                        old_add.extend(["--env", f"{name}={value}"])
                    old_add.extend(["elefante", "--", command, *args])
        if old_add is None:
            return "already-present"
        try:
            removed = runner(remove, capture_output=True, text=True, check=False)
        except OSError:
            return "unavailable"
        if removed.returncode != 0:
            return "failed"
    try:
        added = runner(add, capture_output=True, text=True, check=False)
    except OSError:
        return "unavailable"
    if added.returncode != 0:
        if old_add is not None:
            runner(old_add, capture_output=True, text=True, check=False)
        return "failed"
    try:
        registered = runner(get, capture_output=True, text=True, check=False)
    except OSError:
        registered = subprocess.CompletedProcess(get, returncode=1, stdout="", stderr="")
    if registered.returncode != 0:
        # Do not leave an untrackable replacement behind; restore our prior
        # registration when the host accepted the command but cannot inspect it.
        runner(remove, capture_output=True, text=True, check=False)
        if old_add is not None:
            runner(old_add, capture_output=True, text=True, check=False)
        return "failed"
    if host == "codex":
        guidance_home = codex_home or (home / ".codex" if home is not None else None)
        guidance = configure_codex_guidance(
            codex_home=guidance_home,
            manifest_home=home,
        )
        if guidance not in {"configured", "updated", "already-present"}:
            try:
                removed = runner(remove, capture_output=True, text=True, check=False)
            except OSError:
                return "partial"
            if removed.returncode != 0:
                return "partial"
            if old_add is not None:
                try:
                    restored = runner(
                        old_add, capture_output=True, text=True, check=False
                    )
                except OSError:
                    return "partial"
                if restored.returncode != 0:
                    return "partial"
            return "failed"
    record_host_command(
        key, host, get, add, remove, registered.stdout, home=home
    )
    return "updated" if old_add is not None else "configured"


CLI_BINARIES = (
    ("claude-code", "claude"),
    ("codex", "codex"),
    ("openclaw", "openclaw"),
    ("hermes", "hermes"),
    ("grok", "grok"),
)


def configure_detected_cli_hosts(
    elefante_path: Path,
    python_cmd: str,
    *,
    home: Path | None = None,
    which: Callable[[str], str | None] = shutil.which,
    runner: Runner = subprocess.run,
    selected: set[str] | None = None,
    adopt_legacy: bool = False,
    codex_home: Path | None = None,
    applications: Iterable[Path] | None = None,
) -> dict[str, str]:
    """Use native CLIs only when installed; no raw host config is edited.

    A desktop app's bundled CLI wins over whatever is first on PATH, because
    the app runs its own copy and a renamed product can leave an old one behind.
    """
    results: dict[str, str] = {}
    selected = selected or {host for host, _ in CLI_BINARIES}
    application_dirs = tuple(
        application_roots(home or Path.home(), platform.system())
        if applications is None
        else applications
    )
    for host, binary in CLI_BINARIES:
        if host not in selected:
            continue
        executable = host_executable(
            host,
            binary,
            applications=application_dirs,
            which=which,
            home=home or Path.home(),
        )
        if executable:
            results[host] = configure_cli_host(
                host,
                executable,
                elefante_path,
                python_cmd,
                home=home,
                runner=runner,
                adopt_legacy=adopt_legacy,
                codex_home=codex_home,
            )
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host",
        choices=tuple(host for host, _ in CLI_BINARIES),
        action="append",
    )
    args = parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    selected = set(args.host or {host for host, _ in CLI_BINARIES})
    results = configure_detected_cli_hosts(root, infer_repo_python(root), selected=selected)
    if not results:
        print("No detected Claude Code, Codex, OpenClaw, Hermes, or Grok CLI; no files changed.")
        return 0
    for host, result in results.items():
        print(f"{host}: {result}")
    return 0 if all(result in {"configured", "updated", "already-present"} for result in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
