"""Canonical host-selection contract shared by Elefante installers."""

from __future__ import annotations

from collections.abc import Iterable
import os
import platform
import shutil
from pathlib import Path
from typing import Callable


SUPPORTED_HOSTS = (
    "vscode-copilot",
    "cursor",
    "kiro",
    "gemini",
    "claude-code",
    "codex",
    "openclaw",
    "bob",
    "antigravity",
    "zed",
    "continue",
    "cline",
    "hermes",
    "grok",
    "pi",
    "deepseek-harness",
)

# No agent host is required. A customer connects the hosts they actually use;
# readiness asks for at least one verified connection, not for a named product.
# The name and the report keys built from it are kept so the content-free doctor
# and support-report schema does not change shape.
CERTIFIED_CUSTOMER_HOSTS: frozenset[str] = frozenset()

HOST_LABELS = {
    "vscode-copilot": "VS Code + Copilot",
    "cursor": "Cursor",
    "kiro": "Kiro",
    "gemini": "Gemini CLI",
    "claude-code": "Claude Code",
    "codex": "ChatGPT app (Codex)",
    "openclaw": "OpenClaw",
    "bob": "IBM Bob",
    "antigravity": "Antigravity",
    "zed": "Zed",
    "continue": "Continue",
    "cline": "Cline",
    "hermes": "Hermes Agent",
    "grok": "Grok CLI",
    "pi": "Pi",
    "deepseek-harness": "DeepSeek Harness",
}

VSCODE_FAMILY = frozenset({"vscode-copilot", "bob"})
JSON_HOSTS = frozenset({"cursor", "kiro", "gemini", "cline", "pi"})
CLI_HOSTS = frozenset({"claude-code", "codex", "openclaw", "hermes", "grok"})
ADDITIONAL_HOSTS = frozenset({"zed", "continue", "deepseek-harness"})

# DeepSeek Harness composes its MCP manager only in these profiles (Desktop and
# Web). Headless, ACP and sdk-minimal do not, so a row there would do nothing.
DSH_PROFILES = ("desktop", "web")


def deepseek_harness_home(home: Path, env: dict[str, str] | None = None) -> Path:
    """The DeepSeek Harness home: $DSH_HOME when set and non-empty, else ~/.dsh."""
    override = (env if env is not None else os.environ).get("DSH_HOME", "").strip()
    return Path(override).expanduser() if override else Path(home) / ".dsh"
MANIFEST_SURFACE_ALIASES = {"ibm-bob": "bob"}

# Desktop apps that ship their own copy of a host CLI. The copy inside the app
# is the one the app itself runs, so it is preferred over a stale `codex` or
# `hermes` left on PATH by an earlier install or a renamed product.
BUNDLED_EXECUTABLES = {
    "codex": ("ChatGPT.app/Contents/Resources/codex-cli/bin/codex",),
    "hermes": ("Hermes Agent.app/Contents/Resources/agent-payload/bin/hermes",),
}
# CLIs that an installer finds in the user's home folder, which a minimal PATH
# (the installer's own environment) does not include. Checked before PATH, so the
# binary detection finds is the binary the installer runs.
HOME_EXECUTABLES = {
    "grok": (".grok/bin/grok", ".local/bin/grok"),
}
ANTIGRAVITY_APPS = ("Antigravity.app", "Antigravity IDE.app")

# Antigravity and VS Code/Bob use an explicit host-side approval list. Keep it
# source-checked against the default customer MCP inventory; Task Intelligence
# is intentionally absent because it is developer-only and default-off.
CUSTOMER_ALWAYS_ALLOW_TOOLS = (
    "elefante-Memory",
    "elefante-Recall",
    "elefante-Recover",
    "elefante-GraphConnect",
    "elefante-GraphQuery",
    "elefante-ContextGet",
    "elefante-SessionsList",
    "elefante-SystemStatusGet",
    "elefante-DashboardOpen",
    "elefante-System",
    "elefante-TaskCreate",
    "elefante-TaskUpdate",
    "elefante-TaskGraph",
    "elefante-ETLProcess",
    "elefante-ETLClassify",
    "elefante-DirectiveAdd",
    "elefante-DirectiveList",
    "elefante-DirectiveRemove",
)


def application_roots(home: Path, system: str) -> tuple[Path, ...]:
    """Return the folders where macOS applications are installed."""
    if system == "Darwin":
        return (Path("/Applications"), home / "Applications")
    return ()


def host_executable(
    host: str,
    binary: str,
    *,
    applications: Iterable[Path],
    which: Callable[[str], str | None] = shutil.which,
    home: Path | None = None,
) -> str | None:
    """Find a host CLI: app bundle, then the user's home folder, then PATH."""
    for root in applications:
        for relative in BUNDLED_EXECUTABLES.get(host, ()):
            candidate = Path(root) / relative
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    if home is not None:
        for relative in HOME_EXECUTABLES.get(host, ()):
            candidate = Path(home) / relative
            if candidate.is_file() and os.access(candidate, os.X_OK):
                return str(candidate)
    return which(binary)


def detect_supported_hosts(
    *,
    home: Path | None = None,
    env: dict[str, str] | None = None,
    system: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
    applications: Iterable[Path] | None = None,
) -> set[str]:
    """Detect compatible user-level hosts without creating configuration paths."""
    home = Path(home or Path.home())
    env = env or os.environ
    system = system or platform.system()
    application_dirs = tuple(
        application_roots(home, system) if applications is None else applications
    )
    detected: set[str] = set()

    if system == "Windows":
        appdata = Path(env.get("APPDATA", home / "AppData" / "Roaming"))
        vscode_roots = (appdata / "Code" / "User", appdata / "Code - Insiders" / "User")
        bob_roots = (appdata / "Bob-IDE" / "User", home / ".bob")
    elif system == "Darwin":
        app_support = home / "Library" / "Application Support"
        vscode_roots = (app_support / "Code" / "User", app_support / "Code - Insiders" / "User")
        bob_roots = (app_support / "Bob-IDE" / "User", home / ".bob")
    else:
        config_home = Path(env.get("XDG_CONFIG_HOME", home / ".config"))
        vscode_roots = (config_home / "Code" / "User", config_home / "Code - Insiders" / "User")
        bob_roots = (config_home / "Bob-IDE" / "User", home / ".bob")

    if any(path.is_dir() for path in vscode_roots):
        detected.add("vscode-copilot")
    if any(path.is_dir() for path in bob_roots):
        detected.add("bob")
    if (home / ".cursor").is_dir():
        detected.add("cursor")
    if (home / ".kiro").is_dir():
        detected.add("kiro")
    if (
        (home / ".gemini" / "config").is_dir()
        or (home / ".gemini" / "antigravity").is_dir()
        or any(
            (Path(root) / name).is_dir()
            for root in application_dirs
            for name in ANTIGRAVITY_APPS
        )
        or which("agy")
    ):
        detected.add("antigravity")
    if (home / ".gemini").is_dir() and which("gemini"):
        detected.add("gemini")
    zed_root = (
        Path(env.get("APPDATA", home / "AppData" / "Roaming")) / "Zed"
        if system == "Windows"
        else home / ".config" / "zed"
    )
    if zed_root.is_dir() or which("zed"):
        detected.add("zed")
    if (home / ".continue").is_dir() or which("cn"):
        detected.add("continue")

    # Cline keeps its settings under ~/.cline once it has run. Detecting that
    # folder (not just the extension) matches where the adapter writes.
    if (home / ".cline").is_dir():
        detected.add("cline")

    # Pi keeps its user MCP file under ~/.pi/agent. The folder is the same
    # signal Cursor and Kiro use: the host's own folder, so Pi is detected even
    # when its CLI is not on PATH.
    if (home / ".pi" / "agent").is_dir() or which("pi"):
        detected.add("pi")

    # DeepSeek Harness: its app, or a profile patch file it has already written.
    dsh_root = deepseek_harness_home(home, env)
    if any(
        (Path(root) / "DeepSeek Harness.app").is_dir() for root in application_dirs
    ) or any(
        (dsh_root / "profiles" / profile).is_dir() for profile in DSH_PROFILES
    ):
        detected.add("deepseek-harness")

    for host, executable in (
        ("claude-code", "claude"),
        ("codex", "codex"),
        ("openclaw", "openclaw"),
        ("hermes", "hermes"),
        ("grok", "grok"),
    ):
        if host_executable(
            host,
            executable,
            applications=application_dirs,
            which=which,
            home=home,
        ):
            detected.add(host)
    return detected


def normalize_manifest_surfaces(surfaces: Iterable[str]) -> set[str]:
    """Normalize historical adapter labels to canonical host-selection IDs."""
    return {MANIFEST_SURFACE_ALIASES.get(surface, surface) for surface in surfaces}


def normalize_selected_hosts(hosts: Iterable[str] | None) -> set[str] | None:
    """Return an explicit validated selection, or None for all detected hosts."""
    if hosts is None:
        return None
    selected = set(hosts)
    unsupported = selected.difference(SUPPORTED_HOSTS)
    if unsupported:
        names = ", ".join(sorted(unsupported))
        raise ValueError(f"Unsupported host selection: {names}")
    return selected


def select_family(
    selected_hosts: set[str] | None,
    family: frozenset[str],
) -> set[str] | None:
    """Preserve detect-all semantics or return the explicit family subset."""
    if selected_hosts is None:
        return None
    return selected_hosts.intersection(family)
