# ─────────────────────────────────────────────────────────────────────────────
# NAME    : configure_antigravity.py
# PURPOSE : Write Antigravity's global mcp_config.json to wire Elefante as an
#           MCP server for the Antigravity App, IDE, and CLI. Called by
#           install.py; safe to run standalone.
# WHEN    : Initial Antigravity setup, or after moving the repo to a new path
#           (the config embeds the absolute Python path).
# USAGE   : python scripts/setup/configure_antigravity.py
# NOTES   : Writes ~/.gemini/config/mcp_config.json, the global file the
#           Antigravity documentation names for all three surfaces. Earlier
#           releases wrote ~/.gemini/antigravity/mcp_config.json; an entry this
#           installer wrote there is removed so the server is not listed twice.
#           Safe to re-run; user-owned entries are preserved.
# ─────────────────────────────────────────────────────────────────────────────
"""
Automatic Antigravity MCP Configuration Script
Configures Antigravity to use Elefante MCP server automatically
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from pathlib import Path

_SETUP_DIR = str(Path(__file__).resolve().parent)
if _SETUP_DIR not in sys.path:
    sys.path.insert(0, _SETUP_DIR)

from install_manifest import (  # noqa: E402
    is_elefante_runtime_entry,
    is_unchanged_emitted_json_entry,
    preexisting_container_depth,
    record_emitted_json_entry,
    retire_emitted_json_entry,
    write_json_atomically,
)
from host_selection import ANTIGRAVITY_APPS, application_roots  # noqa: E402

ENTRY_PATH = ("mcpServers", "elefante")


def _infer_repo_python(elefante_path: Path) -> str:
    if sys.platform == "win32":
        candidate = elefante_path / ".venv" / "Scripts" / "python.exe"
    else:
        candidate = elefante_path / ".venv" / "bin" / "python"
    if candidate.exists():
        return str(candidate)
    return sys.executable

def get_antigravity_config_path() -> Path:
    """Global MCP file shared by the Antigravity App, IDE, and CLI."""
    return Path.home() / ".gemini" / "config" / "mcp_config.json"


def get_legacy_antigravity_config_path() -> Path:
    """Where releases before the documented-path fix wrote the entry."""
    return Path.home() / ".gemini" / "antigravity" / "mcp_config.json"


def host_is_detected() -> bool:
    """Return true when Antigravity is installed or has a user configuration root."""
    if get_antigravity_config_path().parent.is_dir():
        return True
    if get_legacy_antigravity_config_path().parent.is_dir():
        return True
    return any(
        (Path(root) / name).is_dir()
        for root in application_roots(Path.home(), platform.system())
        for name in ANTIGRAVITY_APPS
    )


def configure_mcp(argv: list[str] | None = None):
    """Configure Antigravity to use Elefante MCP server"""
    parser = argparse.ArgumentParser(description="Configure Antigravity MCP for Elefante")
    parser.add_argument(
        "--adopt-legacy-elefante",
        action="store_true",
        help="Replace only registrations that structurally identify an older Elefante runtime.",
    )
    args = parser.parse_args(argv or [])

    print("\n" + "=" * 70)
    print("ELEFANTE - Antigravity MCP Configuration")
    print("=" * 70 + "\n")
    
    elefante_path = Path(__file__).resolve().parents[2]
    config_path = get_antigravity_config_path()

    existed_before = config_path.exists()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    if not existed_before:
        print("Antigravity configuration file not found.")
        print(f"Creating: {config_path}")
        settings = {}
    else:
        print(f"Found Antigravity config: {config_path}")
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                settings = json.load(f)
        except json.JSONDecodeError:
            print(f"Error reading {config_path}. Skipping.")
            return False
        except Exception as e:
            print(f"Error accessing {config_path}: {e}")
            return False
        
    # Prepare Elefante config. Antigravity asks before running an MCP tool
    # unless the user adds an allow rule, so no approval list is written here;
    # the documented schema has no `alwaysAllow` key.
    elefante_config = {
        "command": _infer_repo_python(elefante_path),
        "args": ["-m", "src.mcp.stdio_bridge"],
        "cwd": str(elefante_path),
        "env": {
            "PYTHONPATH": str(elefante_path),
            "ELEFANTE_CONFIG_PATH": str(elefante_path / "config.yaml"),
            "ELEFANTE_DAEMON_URL": "http://127.0.0.1:8765/mcp/",
            "ELEFANTE_CLIENT_TOOL": "antigravity",
            "ANONYMIZED_TELEMETRY": "False",
            "unbuffer": "true",
        },
        "disabled": False,
    }
    
    # Inject config
    if not isinstance(settings, dict):
        print(f"Error reading {config_path}: expected a JSON object. Skipping.")
        return False
    depth = preexisting_container_depth(settings, ENTRY_PATH)
    if "mcpServers" not in settings:
        settings["mcpServers"] = {}
    if not isinstance(settings.get("mcpServers"), dict):
        print(f"Error reading {config_path}: mcpServers is not an object. Skipping.")
        return False
    if "elefante" in settings["mcpServers"]:
        owned = is_unchanged_emitted_json_entry(config_path, "antigravity", ENTRY_PATH)
        legacy = is_elefante_runtime_entry(settings["mcpServers"]["elefante"])
        if not owned and not (args.adopt_legacy_elefante and legacy):
            print("Preserved existing user-managed Antigravity Elefante registration.")
            return False
        
    settings["mcpServers"]["elefante"] = elefante_config
    
    # Save settings atomically. Ownership-aware writes preserve user-managed
    # entries, so creating an untracked full-file backup would add stale data
    # without improving recovery.
    print("Saving configuration...")
    try:
        write_json_atomically(config_path, settings)
        record_emitted_json_entry(
            config_path,
            "antigravity",
            ENTRY_PATH,
            created=not existed_before,
            preexisting_depth=depth,
        )
        if retire_emitted_json_entry(
            get_legacy_antigravity_config_path(),
            "antigravity",
            ENTRY_PATH,
            adopt_legacy=args.adopt_legacy_elefante,
        ):
            print("Removed the Elefante entry from the retired Antigravity path.")
        print(f"Antigravity configured successfully at: {config_path}")
        return True
    except PermissionError:
        print("Permission denied writing to config file.")
        print("   This is a known issue in some agentic environments.")
        print("   PLEASE MANUALLY PASTE THIS INTO: " + str(config_path))
        print("\n" + json.dumps(settings, indent=2) + "\n")
        return False
    except Exception as e:
        print(f"Error writing config: {e}")
        return False

if __name__ == "__main__":
    configure_mcp(sys.argv[1:])
