# ─────────────────────────────────────────────────────────────────────────────
# TEST    : tests/test_runtime_entrypoints.py
# PROVES  : The packaged entry point (src/main.py) and the desktop helper
#           (src/desktop.py) have no undefined names, and the CI lint gate
#           that catches that bug class covers all of src/.
# RUN     : pytest tests/test_runtime_entrypoints.py -v
# WHEN    : After changes to src/main.py, src/desktop.py, or the ruff step in
#           .github/workflows/quality.yml.
# ─────────────────────────────────────────────────────────────────────────────
"""Regression tests for undefined names in the runtime entry points."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_no_undefined_names_anywhere_in_src():
    ruff = pytest.importorskip("ruff", reason="ruff is a locked dev dependency")
    del ruff
    result = subprocess.run(
        [sys.executable, "-m", "ruff", "check", "src", "--select", "F821"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr


def test_main_enforces_supported_python_before_dispatch(monkeypatch):
    import src.main as entry

    seen: list[str] = []
    monkeypatch.setattr(entry, "ensure_supported_python", lambda: seen.append("checked"))
    monkeypatch.setattr(entry.sys, "argv", ["elefante", "--mcp"])

    import src.mcp.server as server

    monkeypatch.setattr(server, "main", lambda: 0)

    with pytest.raises(SystemExit) as exit_info:
        entry.main()

    assert seen == ["checked"]
    assert exit_info.value.code == 0


def test_main_stops_on_unsupported_python(monkeypatch):
    import src.main as entry

    def refuse() -> None:
        raise RuntimeError("Elefante requires Python 3.11, 3.12, or 3.13.")

    monkeypatch.setattr(entry, "ensure_supported_python", refuse)
    monkeypatch.setattr(entry.sys, "argv", ["elefante", "--mcp"])

    with pytest.raises(RuntimeError, match="requires Python"):
        entry.main()


def test_desktop_command_builder_runs_for_source_and_frozen(monkeypatch):
    tk = pytest.importorskip("tkinter", reason="desktop helper needs tkinter")
    del tk
    import src.desktop as desktop

    monkeypatch.delattr(desktop.sys, "frozen", raising=False)
    executable, args = desktop.get_elefante_command()
    assert executable == sys.executable
    assert args == ["-m", "src.main", "--mcp"]

    monkeypatch.setattr(desktop.sys, "frozen", True, raising=False)
    executable, args = desktop.get_elefante_command()
    assert executable == sys.executable
    assert args == ["--mcp"]
