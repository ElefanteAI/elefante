"""Connect DeepSeek Harness through its profile patch file (cordis.patch.yml).

DeepSeek Harness composes MCP servers from YAML patch rows, not from a JSON
``mcpServers`` object. This adapter appends one ``insert`` row, inside a marked
block, to the patch file of each target profile that already exists (``desktop``
and ``web``). It never creates a profile or a file, never edits package.json,
cordis.yml or the home-level patch file, and never runs ``dsh plugin add``.

YAML is validated by a subprocess on the repository virtual environment's
Python, because the installer's own interpreter has no PyYAML.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_SETUP_DIR = str(Path(__file__).resolve().parent)
if _SETUP_DIR not in sys.path:
    sys.path.insert(0, _SETUP_DIR)

from host_selection import DSH_PROFILES, deepseek_harness_home  # noqa: E402
from install_manifest import (  # noqa: E402
    is_unchanged_emitted_text_block,
    manifest_path,
    record_emitted_text_block,
    write_text_atomically,
)

SURFACE = "deepseek-harness"
START = "# >>> ELEFANTE MANAGED MCP SERVER START"
END = "# <<< ELEFANTE MANAGED MCP SERVER END"
DAEMON_URL = "http://127.0.0.1:8765/mcp/"
_REPO_ROOT = Path(__file__).resolve().parents[2]
# Exact block emitted by releases before the authenticated stdio bridge. Kept
# only to recognize and migrate an unchanged installer-owned legacy block.
LEGACY_ROW = "\n".join(
    [
        START,
        "- insert:",
        "    - id: mcp-server-elefante",
        "      name: '@deepseek-ai/dsh-mcp-manager/server'",
        "      config:",
        "        serverName: elefante",
        "        transport: streamable-http",
        f"        url: {DAEMON_URL}",
        "        headers:",
        "          X-Elefante-Client-Tool: deepseek-harness",
        END,
    ]
)


def row(python_cmd: str, repo_root: Path | None = None) -> str:
    """Build the authenticated stdio-bridge MCP-manager row.

    The bridge reads the daemon bearer token per request and injects it into
    the loopback HTTP call, so no credential is embedded in the DSH profile.
    Paths are JSON-quoted, which is valid YAML double-quoted scalar syntax.
    """
    root = (repo_root or _REPO_ROOT).resolve()
    command = str(python_cmd)
    return "\n".join(
        [
            START,
            "- insert:",
            "    - id: mcp-server-elefante",
            "      name: '@deepseek-ai/dsh-mcp-manager/server'",
            "      config:",
            "        serverName: elefante",
            "        transport: stdio",
            f"        command: {json.dumps(command)}",
            "        args:",
            "          - -m",
            "          - src.mcp.stdio_bridge",
            f"        cwd: {json.dumps(str(root))}",
            "        env:",
            f"          PYTHONPATH: {json.dumps(str(root))}",
            f"          ELEFANTE_CONFIG_PATH: {json.dumps(str(root / 'config.yaml'))}",
            f"          ELEFANTE_DAEMON_URL: {json.dumps(DAEMON_URL)}",
            "          ELEFANTE_CLIENT_TOOL: deepseek-harness",
            END,
        ]
    )


# Kept as a module-level example for marker/duplicate checks and tests. Actual
# installs build the row for the Python runtime passed by the caller.
ROW = row(sys.executable)
# Any user row with either marker claims the server name, so ours is never added.
FOREIGN_MARKERS = ("mcp-server-elefante", "serverName: elefante")
# Counts top-level list items. Any tag YAML does not define (DSH's `!!js`
# expands to `tag:yaml.org,2002:js`) loads as an opaque value, as in DeepSeek
# Harness's own loader; invalid YAML still fails. Prints -1 for a non-list.
_VALIDATOR = """
import sys, yaml
class Loader(yaml.SafeLoader):
    pass
Loader.add_constructor(None, lambda loader, node: None)
with open(sys.argv[1], encoding='utf-8') as handle:
    document = yaml.load(handle, Loader=Loader)
print(len(document) if isinstance(document, list) else -1)
"""
OK_STATUSES = frozenset({"configured", "already-present", "migrated"})


def item_count(python_cmd: str, path: Path) -> int | None:
    """Return the list length, -1 for a non-list, or None when validation cannot run."""
    try:
        result = subprocess.run(
            [python_cmd, "-c", _VALIDATOR, str(path)],
            capture_output=True,
            text=True,
            check=False,
            timeout=20,
        )
        return int(result.stdout.strip()) if result.returncode == 0 else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def _insert(text: str, items: int, row_text: str) -> tuple[str, str] | None:
    """Return (updated text, leading separator), or None when the file is refused."""
    if items > 0:
        leading = "" if text.endswith("\n") else "\n"
        return text + leading + row_text + "\n", leading
    # An empty list is accepted only as the exact template DSH writes: comments,
    # then one `[]` line. Comment-only or empty files are refused, because
    # DeepSeek Harness itself refuses to start with them.
    lines = text.split("\n")
    body = [index for index, line in enumerate(lines) if line.strip() and not line.lstrip().startswith("#")]
    if len(body) != 1 or lines[body[0]] != "[]" or not text.endswith("\n"):
        return None
    lines[body[0]: body[0] + 1] = row_text.split("\n")
    return "\n".join(lines), ""


def _legacy_details(path: Path, manifest_home: Path) -> dict | None:
    """Return prior ownership metadata only for this exact legacy block."""
    try:
        details = json.loads(manifest_path(manifest_home).read_text(encoding="utf-8"))
        entry = details["files"][str(path.resolve())]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(entry, dict):
        return None
    if (
        entry.get("surface") != SURFACE
        or entry.get("kind") != "text-block"
        or entry.get("start_marker") != START
        or entry.get("end_marker") != END
    ):
        return None
    return entry


def _migrate_legacy(
    path: Path,
    python_cmd: str,
    manifest_home: Path,
) -> str:
    """Replace an unchanged pre-auth raw HTTP block with the stdio bridge row.

    Ownership is proven by the exact legacy block bytes; a user-edited block is
    never migrated. The prior ownership metadata (when present) is carried over
    so uninstall still restores the original file.
    """
    try:
        original = path.read_bytes()
        text = original.decode("utf-8")
        start = text.index(START)
        end = text.index(END) + len(END)
        block = text[start:end]
        if block != LEGACY_ROW or text.count(START) != 1 or text.count(END) != 1:
            return "preserved"
        items = item_count(python_cmd, path)
        if items is None or items < 0:
            return "refused"
        expected = row(python_cmd)
        updated = text[:start] + expected + text[end:]
        previous = _legacy_details(path, manifest_home)
        leading = (
            previous.get("leading_separator")
            if isinstance(previous, dict)
            and isinstance(previous.get("leading_separator"), str)
            else ""
        )
        trailing = (
            previous.get("trailing_separator")
            if isinstance(previous, dict)
            and isinstance(previous.get("trailing_separator"), str)
            else "\n"
        )
        restore = (
            previous.get("restore_if_empty")
            if isinstance(previous, dict)
            and isinstance(previous.get("restore_if_empty"), str)
            else "[]"
        )
        if path.read_bytes() != original:
            return "refused"
        write_text_atomically(path, updated)
        try:
            if item_count(python_cmd, path) != items:
                raise RuntimeError("patch file changed shape during migration")
            record_emitted_text_block(
                path,
                SURFACE,
                START,
                END,
                created=False,
                leading_separator=leading,
                trailing_separator=trailing,
                home=manifest_home,
                restore_if_empty=restore,
            )
        except (OSError, RuntimeError):
            write_text_atomically(path, text)
            return "failed"
        return "migrated"
    except (OSError, UnicodeDecodeError, ValueError):
        return "refused"


def install_profile(path: Path, python_cmd: str, manifest_home: Path) -> str:
    """Add the row to one patch file, or change nothing and say why."""
    if path.is_symlink():
        return "refused"
    expected_row = row(python_cmd)
    try:
        original = path.read_bytes()
        text = original.decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return "refused"
    if "\r" in text:
        return "refused"
    if text.count(START) or text.count(END):
        if text.count(START) != 1 or text.count(END) != 1:
            return "refused"
        block = text[text.index(START): text.index(END) + len(END)]
        if block == LEGACY_ROW:
            return _migrate_legacy(path, python_cmd, manifest_home)
        owned = is_unchanged_emitted_text_block(path, SURFACE, START, END, home=manifest_home)
        return "already-present" if block == expected_row and owned else "preserved"
    if any(marker in text for marker in FOREIGN_MARKERS):
        return "preserved"

    items = item_count(python_cmd, path)
    if items is None or items < 0:
        return "refused"
    planned = _insert(text, items, expected_row)
    if planned is None:
        return "refused"
    updated, leading = planned
    try:
        # DeepSeek Harness writes this file too; never replace a newer version.
        if path.read_bytes() != original:
            return "refused"
        write_text_atomically(path, updated)
        if item_count(python_cmd, path) != items + 1:
            raise RuntimeError("patch file did not validate after the write")
        record_emitted_text_block(
            path,
            SURFACE,
            START,
            END,
            created=False,
            leading_separator=leading,
            trailing_separator="\n",
            home=manifest_home,
            restore_if_empty="[]",
        )
    except (OSError, RuntimeError):
        write_text_atomically(path, text)
        return "failed"
    return "configured"


def configure_deepseek_harness(
    python_cmd: str,
    *,
    home: Path,
    env: dict[str, str] | None = None,
    manifest_home: Path | None = None,
) -> dict[str, str]:
    """Return one status per existing target profile; create nothing else."""
    root = deepseek_harness_home(home, env)
    results: dict[str, str] = {}
    for profile in DSH_PROFILES:
        path = root / "profiles" / profile / "cordis.patch.yml"
        if path.is_file() and not path.is_symlink():
            results[profile] = install_profile(path, python_cmd, manifest_home or home)
    return results


def is_configured(results: dict[str, str]) -> bool:
    """True only when at least one profile is connected and none failed."""
    return bool(results) and all(status in OK_STATUSES for status in results.values())


def main(argv: list[str] | None = None) -> int:
    import argparse
    import os

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", choices=("deepseek-harness",), action="append")
    parser.parse_args(argv)
    root = Path(__file__).resolve().parents[2]
    candidate = root / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    python_cmd = str(candidate) if candidate.exists() else sys.executable
    results = configure_deepseek_harness(python_cmd, home=Path.home())
    if not results:
        print("No DeepSeek Harness profile patch file found; no files changed.")
        return 0
    for profile, status in results.items():
        print(f"deepseek-harness/{profile}: {status}")
    return 0 if is_configured(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
