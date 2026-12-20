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

import subprocess
import sys
from pathlib import Path

_SETUP_DIR = str(Path(__file__).resolve().parent)
if _SETUP_DIR not in sys.path:
    sys.path.insert(0, _SETUP_DIR)

from host_selection import DSH_PROFILES, deepseek_harness_home  # noqa: E402
from install_manifest import (  # noqa: E402
    is_unchanged_emitted_text_block,
    record_emitted_text_block,
    write_text_atomically,
)

SURFACE = "deepseek-harness"
START = "# >>> ELEFANTE MANAGED MCP SERVER START"
END = "# <<< ELEFANTE MANAGED MCP SERVER END"
DAEMON_URL = "http://127.0.0.1:8765/mcp/"
ROW = "\n".join(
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
OK_STATUSES = frozenset({"configured", "already-present"})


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


def _insert(text: str, items: int) -> tuple[str, str] | None:
    """Return (updated text, leading separator), or None when the file is refused."""
    if items > 0:
        leading = "" if text.endswith("\n") else "\n"
        return text + leading + ROW + "\n", leading
    # An empty list is accepted only as the exact template DSH writes: comments,
    # then one `[]` line. Comment-only or empty files are refused, because
    # DeepSeek Harness itself refuses to start with them.
    lines = text.split("\n")
    body = [index for index, line in enumerate(lines) if line.strip() and not line.lstrip().startswith("#")]
    if len(body) != 1 or lines[body[0]] != "[]" or not text.endswith("\n"):
        return None
    lines[body[0]: body[0] + 1] = ROW.split("\n")
    return "\n".join(lines), ""


def install_profile(path: Path, python_cmd: str, manifest_home: Path) -> str:
    """Add the row to one patch file, or change nothing and say why."""
    if path.is_symlink():
        return "refused"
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
        owned = is_unchanged_emitted_text_block(path, SURFACE, START, END, home=manifest_home)
        return "already-present" if block == ROW and owned else "preserved"
    if any(marker in text for marker in FOREIGN_MARKERS):
        return "preserved"

    items = item_count(python_cmd, path)
    if items is None or items < 0:
        return "refused"
    planned = _insert(text, items)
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

