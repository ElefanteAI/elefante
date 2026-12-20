# ─────────────────────────────────────────────────────────────────────────────
# TEST    : tests/test_install_setup.py
# PROVES  : Installer lifecycle contracts: state tracking, daemon service,
#           host registration ownership/refresh/rollback, safe uninstall,
#           dependency bootstrap, and seed-memory guard behavior.
# RUN     : pytest tests/test_install_setup.py -v
# WHEN    : After changes to scripts/setup/, scripts/lifecycle/, or installer
#           ownership logic.
# ─────────────────────────────────────────────────────────────────────────────
from __future__ import annotations

import asyncio
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import zipfile

import pytest
from packaging.requirements import Requirement


ROOT = Path(__file__).resolve().parents[1]
TEST_SOURCE_COMMIT = "a" * 40


def _ready_recall_inspection(*_args):
    return {
        "handshake_ready": True,
        "tool_count": 18,
        "tool_present": True,
        "annotations_read_only": True,
        "probe_status": "no_match",
        "probe_read_only": True,
        "recall_ready": True,
        "diagnostic": None,
    }


def _write_customer_runtime_identity(repo: Path, home: Path, version: str) -> Path:
    """Create one internally consistent installed-customer identity fixture."""
    source_dir = repo / "src"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "__init__.py").write_text(
        f'__version__ = "{version}"\n',
        encoding="utf-8",
    )
    build_identity = {
        "schema_version": 1,
        "version": version,
        "source_commit": TEST_SOURCE_COMMIT,
        "source_clean": True,
        "release_channel": "candidate",
    }
    (repo / "elefante-build.json").write_text(
        json.dumps(build_identity),
        encoding="utf-8",
    )
    manifest = home / ".elefante" / "install-manifest.json"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "files": {},
                "commands": {},
                "runtime": {
                    "app_root": str(repo),
                    "data_root": str(home / ".elefante" / "data"),
                    "scope": "customer",
                    "version": version,
                    "source_commit": TEST_SOURCE_COMMIT,
                    "source_clean": True,
                    "release_channel": "candidate",
                },
            }
        ),
        encoding="utf-8",
    )
    return manifest


def test_installer_entrypoint_starts_without_product_dependencies():
    """A clean machine must reach installer setup before dependencies exist."""
    result = subprocess.run(
        [sys.executable, "-S", str(ROOT / "scripts/setup/install.py"), "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "--release-profile" in result.stdout
    assert "ModuleNotFoundError" not in result.stderr


def test_project_registry_preflight_imports_without_product_dependencies():
    """Clean-install project planning must run before Pydantic is installed."""
    result = subprocess.run(
        [
            sys.executable,
            "-S",
            "-c",
            (
                "from src.core.project_registry import "
                "ProjectRegistry, ProjectRegistryError; "
                "assert ProjectRegistry and ProjectRegistryError"
            ),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "ModuleNotFoundError" not in result.stderr


def test_client_health_checks_customer_baseline_without_developer_sdd(monkeypatch):
    from scripts.verify import verify_health
    from src.core.directive_store import CLIENT_SYSTEM_DIRECTIVE_DEFINITIONS

    class Orchestrator:
        async def ensure_system_baseline(self):
            return {"success": True}

    class DirectiveStore:
        def list_all(self):
            return [
                {"id": directive_id, "content": content}
                for directive_id, content in CLIENT_SYSTEM_DIRECTIVE_DEFINITIONS
            ]

    monkeypatch.setattr(verify_health, "get_orchestrator", Orchestrator)
    monkeypatch.setattr(verify_health, "get_directive_store", DirectiveStore)
    monkeypatch.setattr(verify_health, "is_client_runtime", lambda: True)

    result = asyncio.run(verify_health.check_system_baseline())

    assert result["status"] == "healthy"
    assert result["profile"] == "client"
    assert result["missing_directives"] == []
    assert result["developer_directives"] == []
    assert result["specifications"] == "not-applicable"


def test_requirements_pin_every_declared_direct_dependency():
    requirements = (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines()
    declared = [line.strip() for line in requirements if line.strip() and not line.lstrip().startswith("#")]
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")

    assert declared
    assert all("==" in dependency for dependency in declared), declared
    assert all(
        ">" not in dependency and "<" not in dependency and "~" not in dependency
        for dependency in declared
    ), declared
    assert "uv pip compile --universal --generate-hashes" in lock
    assert "--hash=sha256:" in lock
    assert all(dependency in lock for dependency in declared), declared


def _runtime_requirements() -> list[str]:
    values: list[str] = []
    active = "runtime"
    for raw_line in (ROOT / "requirements.txt").read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("# Development Dependencies"):
            active = "development"
            continue
        if active == "runtime" and line and not line.startswith("#"):
            values.append(line)
    return values


def test_client_runtime_requirements_match_the_product_runtime_contract():
    client_requirements = [
        line.strip()
        for line in (ROOT / "requirements.client.txt").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]

    assert set(client_requirements) == set(_runtime_requirements())
    assert not {
        "black==26.3.1",
        "mypy==1.20.2",
        "pytest==9.0.3",
        "pytest-asyncio==1.4.0",
        "ruff==0.1.15",
    } & set(client_requirements)


def test_isolated_package_wheel_preserves_src_runtime_contract(tmp_path):
    """The installable wheel must match the checkout's `python -m src...` contract."""
    package_root = tmp_path / "package"
    package_root.mkdir()
    for filename in ("setup.py", "README.md", "requirements.txt"):
        shutil.copy2(ROOT / filename, package_root / filename)
    shutil.copytree(ROOT / "src", package_root / "src")
    wheel_dir = tmp_path / "wheels"
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "wheel",
            "--no-deps",
            "--no-build-isolation",
            "--wheel-dir",
            str(wheel_dir),
            ".",
        ],
        cwd=package_root,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    wheel = next(wheel_dir.glob("elefante-*.whl"))
    with zipfile.ZipFile(wheel) as archive:
        names = set(archive.namelist())
        metadata_path = next(name for name in names if name.endswith(".dist-info/METADATA"))
        metadata = archive.read(metadata_path).decode("utf-8")

    assert {"src/__init__.py", "src/mcp/server.py", "src/core/sqlite_vector_store.py"} <= names
    metadata_requirements = [
        Requirement(line.removeprefix("Requires-Dist: "))
        for line in metadata.splitlines()
        if line.startswith("Requires-Dist: ") and "; extra ==" not in line
    ]
    actual = {requirement.name.lower(): str(requirement.specifier) for requirement in metadata_requirements}
    expected = {
        requirement.name.lower(): str(requirement.specifier)
        for requirement in map(Requirement, _runtime_requirements())
    }
    assert actual == expected

    installed = tmp_path / "installed"
    installed_result = subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--no-deps",
            "--target",
            str(installed),
            str(wheel),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
    )
    assert installed_result.returncode == 0, installed_result.stderr
    import_result = subprocess.run(
        [sys.executable, "-c", "from src.mcp import stdio_bridge; print(stdio_bridge.DEFAULT_DAEMON_URL)"],
        cwd=tmp_path,
        env={**os.environ, "PYTHONPATH": str(installed)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert import_result.returncode == 0, import_result.stderr
    assert import_result.stdout.strip() == "http://127.0.0.1:8765/mcp/"


def test_readme_and_install_guide_match_current_runtime_and_host_contract():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    install_guide = (ROOT / "docs/how-to/install.md").read_text(encoding="utf-8")
    normalized_install_guide = " ".join(install_guide.split())
    run_guide = (ROOT / "docs/how-to/run-mcp-server.md").read_text(encoding="utf-8")
    docs_index = (ROOT / "docs/README.md").read_text(encoding="utf-8")
    normalized_docs_index = " ".join(docs_index.split())
    scripts_index = (ROOT / "scripts/README.md").read_text(encoding="utf-8")

    assert "mcp==1.30.0" in _runtime_requirements()
    assert "MCP 1.30.0" in readme
    assert "SQLite vectors" in readme
    for document in (readme, install_guide, run_guide):
        assert "1.23.1" not in document
    for host in ("Gemini CLI", "Claude Code", "Codex", "OpenClaw"):
        assert host in install_guide
        assert host in normalized_docs_index
    for adapter in (
        "configure_vscode_bob.py",
        "configure_cursor_kiro.py",
        "configure_antigravity.py",
        "configure_cli_agents.py",
    ):
        assert adapter not in install_guide
        assert adapter in scripts_index
    assert "transport-only" in run_guide
    assert "one durable store owner" in run_guide
    assert "configured embedded vector store" in scripts_index
    assert "SQLite snapshot support remains" not in scripts_index
    assert "Fresh installations use SQLite vectors plus Kuzu" in install_guide
    assert "Explicit paths in `config.yaml` remain authoritative" in normalized_install_guide
    assert "would contain its own recovery directory" in scripts_index


def test_python_runtime_range_matches_installer_and_package_metadata():
    from src.utils.version import get_supported_python_message, is_supported_python

    installer = (ROOT / "scripts/setup/install.py").read_text(encoding="utf-8")
    setup_metadata = (ROOT / "setup.py").read_text(encoding="utf-8")

    assert not is_supported_python((3, 10))
    assert is_supported_python((3, 11))
    assert is_supported_python((3, 12))
    assert is_supported_python((3, 13))
    assert not is_supported_python((3, 14))
    assert "3.11, 3.12, or 3.13" in get_supported_python_message((3, 14))
    assert "Python 3.11, 3.12, or 3.13" in installer
    for version in ("3.11", "3.12", "3.13"):
        assert f"Programming Language :: Python :: {version}" in setup_metadata


def test_install_requires_two_gigabytes_not_five():
    """The customer runtime is about 0.6 GB (186 MB environment + 436 MB model)."""
    installer = _load_module(ROOT / "scripts/setup/install.py", "install_disk_module")

    assert installer.REQUIRED_FREE_BYTES == 2_000_000_000
    source = (ROOT / "scripts/setup/install.py").read_text(encoding="utf-8")
    assert "5_000_000_000" not in source
    guide = (ROOT / "docs/how-to/install.md").read_text(encoding="utf-8")
    assert "at least 2 GB of free disk space" in guide
    assert "5 GB" not in guide


def _load_module(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Failed to load module from {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_customer_installer_requires_identity_bound_to_payload(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_identity_module")
    identity = {
        "schema_version": 1,
        "version": module.ELEFANTE_VERSION,
        "source_commit": TEST_SOURCE_COMMIT,
        "source_clean": True,
        "release_channel": "candidate",
    }
    (tmp_path / "elefante-build.json").write_text(
        json.dumps(identity),
        encoding="utf-8",
    )

    assert module.resolve_runtime_provenance(
        root_dir=tmp_path,
        installation_scope="customer",
        release_profile="client",
        expected_version=module.ELEFANTE_VERSION,
        source_commit=TEST_SOURCE_COMMIT,
        release_channel="candidate",
        source_clean=True,
    ) == identity

    with pytest.raises(ValueError, match="do not match"):
        module.resolve_runtime_provenance(
            root_dir=tmp_path,
            installation_scope="customer",
            release_profile="client",
            expected_version=module.ELEFANTE_VERSION,
            source_commit="b" * 40,
            release_channel="candidate",
            source_clean=True,
        )


def test_build_dashboard_ui_prefers_bundled_assets(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_setup_module")
    module.logger = module.Logger(spinner_enabled=False)

    bundled_index = tmp_path / "src" / "dashboard" / "ui" / "dist" / "index.html"
    bundled_index.parent.mkdir(parents=True, exist_ok=True)
    bundled_index.write_text("<html></html>", encoding="utf-8")

    assert module.build_dashboard_ui(tmp_path) == "bundled"


def test_install_state_tracker_writes_status_and_summary(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_state_tracker_module")
    logger = module.Logger(spinner_enabled=False)
    status_file = tmp_path / "status.txt"
    summary_file = tmp_path / "summary.txt"
    log_file = tmp_path / "install.log"

    tracker = module.InstallStateTracker(
        root_dir=tmp_path,
        logger=logger,
        status_file=status_file,
        summary_file=summary_file,
        log_file=log_file,
    )

    tracker.start_stage("1", "Environment Setup", "Preparing repository virtual environment")
    tracker.complete_stage("1", "Environment Setup", "Using repository Python")
    tracker.finish(True, next_action="restart your IDE")

    status_contents = status_file.read_text(encoding="utf-8")
    summary_contents = summary_file.read_text(encoding="utf-8")

    assert "installer_state=completed" in status_contents
    assert "final_note=restart your IDE" in status_contents
    assert "1|Environment Setup|COMPLETE|Using repository Python" in summary_contents


def test_install_state_tracker_retries_and_records_reflection(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_state_tracker_reflection_module")
    logger = module.Logger(spinner_enabled=False)
    status_file = tmp_path / "status.txt"
    summary_file = tmp_path / "summary.txt"
    log_file = tmp_path / "install.log"
    tracker = module.InstallStateTracker(
        root_dir=tmp_path,
        logger=logger,
        status_file=status_file,
        summary_file=summary_file,
        log_file=log_file,
        require_postconditions=True,
    )
    outcomes = iter([False, True])
    repairs = []

    tracker.start_stage("1", "Environment Setup", "Preparing repository virtual environment")
    assert tracker.complete_stage(
        "1",
        "Environment Setup",
        "Using repository Python",
        postcondition=lambda: next(outcomes),
        retry=lambda: repairs.append("repair"),
        max_attempts=2,
    )
    assert tracker.finish(True, next_action="restart your IDE")

    status_contents = status_file.read_text(encoding="utf-8")
    summary_contents = summary_file.read_text(encoding="utf-8")
    assert repairs == ["repair"]
    assert "completion_verified=true" in status_contents
    assert "reflection_count=1" in status_contents
    assert "|2|true|expected=Environment Setup postcondition passes" in summary_contents


def test_install_state_tracker_rejects_unverified_completion(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_state_tracker_fail_closed_module")
    logger = module.Logger(spinner_enabled=False)
    tracker = module.InstallStateTracker(
        root_dir=tmp_path,
        logger=logger,
        status_file=tmp_path / "status.txt",
        summary_file=tmp_path / "summary.txt",
        log_file=tmp_path / "install.log",
        require_postconditions=True,
    )

    tracker.start_stage("1", "Environment Setup")
    assert not tracker.complete_stage("1", "Environment Setup", max_attempts=1)
    assert not tracker.finish(True)

    status_contents = (tmp_path / "status.txt").read_text(encoding="utf-8")
    assert "installer_state=failed" in status_contents
    assert "completion_verified=false" in status_contents


def test_install_state_tracker_renders_persisted_file_routing(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_state_tracker_routing_module")
    logger = module.Logger(spinner_enabled=False)
    status_file = tmp_path / "status.txt"
    summary_file = tmp_path / "summary.txt"
    log_file = tmp_path / "install.log"

    tracker = module.InstallStateTracker(
        root_dir=tmp_path,
        logger=logger,
        status_file=status_file,
        summary_file=summary_file,
        log_file=log_file,
    )

    lines = tracker.render_persisted_file_routing()

    assert lines[0] == "Read these persisted installer files in order:"
    assert str(summary_file) in lines[1]
    assert str(status_file) in lines[2]
    assert str(log_file) in lines[3]


def test_install_dependencies_bootstraps_pip_when_missing(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_setup_pip_bootstrap_module")
    module.logger = module.Logger(spinner_enabled=False)

    calls: list[list[str]] = []
    pip_version_checks = 0

    def fake_run_command(cmd, cwd=None, shell=False, env=None):
        nonlocal pip_version_checks
        del cwd, shell, env
        calls.append(cmd)

        if cmd[2:] == ["pip", "--version"]:
            pip_version_checks += 1
            return pip_version_checks > 1

        if cmd[2:] == ["ensurepip", "--upgrade"]:
            return True

        if cmd[2:] == ["pip", "install", "--upgrade", "pip"]:
            return True

        if cmd[2:] == ["pip", "install", "--require-hashes", "-r", "requirements.lock"]:
            return True

        raise AssertionError(f"Unexpected command: {cmd}")

    monkeypatch.setattr(module, "run_command", fake_run_command)

    (tmp_path / "requirements.lock").write_text("example==1.0 --hash=sha256:example", encoding="utf-8")
    result = module.install_dependencies(tmp_path, "/tmp/venv/bin/python")

    assert result is True
    assert calls == [
        ["/tmp/venv/bin/python", "-m", "pip", "--version"],
        ["/tmp/venv/bin/python", "-m", "ensurepip", "--upgrade"],
        ["/tmp/venv/bin/python", "-m", "pip", "--version"],
        ["/tmp/venv/bin/python", "-m", "pip", "install", "--upgrade", "pip"],
        ["/tmp/venv/bin/python", "-m", "pip", "install", "--require-hashes", "-r", "requirements.lock"],
    ]


def test_install_dependencies_refuses_to_resolve_without_the_checked_in_lock(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_setup_missing_lock_module")
    module.logger = module.Logger(spinner_enabled=False)
    calls: list[list[str]] = []
    monkeypatch.setattr(module, "run_command", lambda command, **_: calls.append(command) or True)

    assert module.install_dependencies(tmp_path, "/tmp/venv/bin/python") is False
    assert calls == []


def test_client_install_dependencies_use_the_runtime_only_lock(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_setup_client_lock_module")
    module.logger = module.Logger(spinner_enabled=False)
    calls: list[list[str]] = []
    monkeypatch.setattr(module, "run_command", lambda command, **_: calls.append(command) or True)
    (tmp_path / "requirements.client.lock").write_text(
        "example==1.0 --hash=sha256:example", encoding="utf-8"
    )

    assert module.install_dependencies(tmp_path, "/tmp/venv/bin/python", "client") is True
    assert calls[-1] == [
        "/tmp/venv/bin/python",
        "-m",
        "pip",
        "install",
        "--require-hashes",
        "-r",
        "requirements.client.lock",
    ]


def test_daemon_service_renders_user_scope_macos_and_linux_units(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_service_module")
    monkeypatch.setattr(
        module.shutil,
        "which",
        lambda command: "/Applications/ChatGPT.app/Contents/Resources/codex"
        if command == "codex"
        else None,
    )
    mac_path = module.service_path(tmp_path, "Darwin")
    linux_path = module.service_path(tmp_path, "Linux")

    assert mac_path == tmp_path / "Library/LaunchAgents/ai.elefante.daemon.plist"
    assert linux_path == tmp_path / ".config/systemd/user/ai.elefante.daemon.service"
    assert "src.mcp.daemon" in module.render_service(tmp_path, "Darwin")
    assert "KeepAlive" in module.render_service(tmp_path, "Darwin")
    assert "/Applications/ChatGPT.app/Contents/Resources" in module.render_service(tmp_path, "Darwin")
    assert "src.mcp.daemon" in module.render_service(tmp_path, "Linux")
    assert "Restart=on-failure" in module.render_service(tmp_path, "Linux")

    windows_path = module.service_path(tmp_path, "Windows")
    windows_service = module.render_service(tmp_path, "Windows")
    assert windows_path == tmp_path / ".elefante/services/ai.elefante.daemon.xml"
    assert "LogonTrigger" in windows_service
    assert "RestartOnFailure" in windows_service
    assert "src.mcp.daemon" in windows_service


def test_daemon_service_status_reports_ownership_runtime_and_health(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_service_status_module")
    service = module.service_path(tmp_path, "Linux")
    service.parent.mkdir(parents=True)
    service.write_text(module.render_service(tmp_path, "Linux"), encoding="utf-8")
    module.record_emitted_file(service, "daemon-service", tmp_path)

    def runner(command, **_):
        assert command == ["systemctl", "--user", "is-active", "ai.elefante.daemon"]
        return subprocess.CompletedProcess(command, 0, stdout="active\n")

    status = module.service_status(
        tmp_path, "Linux", runner=runner, health_check=lambda: True
    )

    assert status == {
        "platform": "Linux",
        "service_file": str(service),
        "service_file_exists": True,
        "service_file_ownership": "owned",
        "service_runtime": "active",
        "daemon_health": True,
    }


def test_daemon_service_status_preserves_the_distinction_between_missing_and_modified(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_service_unowned_status_module")
    service = module.service_path(tmp_path, "Linux")
    status = module.service_status(
        tmp_path,
        "Linux",
        runner=lambda command, **_: subprocess.CompletedProcess(command, 3, stdout="inactive\n"),
        health_check=lambda: False,
    )
    assert status["service_file"] == str(service)
    assert status["service_file_ownership"] == "absent"
    assert status["service_runtime"] == "inactive"
    assert status["daemon_health"] is False

    service.parent.mkdir(parents=True)
    service.write_text("user managed", encoding="utf-8")
    modified = module.service_status(
        tmp_path,
        "Linux",
        runner=lambda command, **_: subprocess.CompletedProcess(command, 3, stdout="inactive\n"),
        health_check=lambda: False,
    )
    assert modified["service_file_ownership"] == "modified_or_untracked"


def test_daemon_service_stop_and_start_preserve_the_owned_linux_unit(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_pause_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Linux")
    path.parent.mkdir(parents=True)
    path.write_text(module.render_service(home, "Linux"), encoding="utf-8")
    module.record_emitted_file(path, "daemon-service", home)
    commands = []
    monkeypatch.setattr(module, "_run_optional", lambda command, apply: commands.append((command, apply)))
    monkeypatch.setattr(module, "_run", lambda command, apply: commands.append((command, apply)))

    assert module.stop(home, apply=True, system="Linux", health_check=lambda: False)
    assert path.exists()
    assert module.is_unchanged_emitted_file(path, home)
    assert module.start(home, apply=True, system="Linux", health_check=lambda: True)

    assert commands == [
        (["systemctl", "--user", "stop", "ai.elefante.daemon"], True),
        (["systemctl", "--user", "start", "ai.elefante.daemon"], True),
    ]


def test_daemon_service_stop_refuses_a_modified_unit(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_pause_refusal_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Linux")
    path.parent.mkdir(parents=True)
    path.write_text("user managed service", encoding="utf-8")
    commands = []
    monkeypatch.setattr(module, "_run_optional", lambda command, apply: commands.append((command, apply)))

    assert not module.stop(home, apply=True, system="Linux", health_check=lambda: True)
    assert path.read_text(encoding="utf-8") == "user managed service"
    assert commands == []


def test_daemon_install_preserves_an_untracked_or_modified_service(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_install_preserve_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Linux")
    path.parent.mkdir(parents=True)
    path.write_text("user managed service", encoding="utf-8")
    commands = []
    monkeypatch.setattr(module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(module, "_run", lambda command, apply: commands.append((command, apply)))

    assert module.install(home, apply=True) == path
    assert path.read_text(encoding="utf-8") == "user managed service"
    assert commands == []


def test_daemon_service_cli_returns_nonzero_when_it_preserves_a_user_service(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_install_conflict_cli_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Linux")
    path.parent.mkdir(parents=True)
    path.write_text("user managed service", encoding="utf-8")
    monkeypatch.setattr(module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(module.Path, "home", staticmethod(lambda: home))
    monkeypatch.setattr(module.sys, "argv", ["daemon_service.py", "install"])

    with pytest.raises(SystemExit) as exited:
        module.main()

    assert exited.value.code == 2
    assert path.read_text(encoding="utf-8") == "user managed service"


def test_daemon_install_refreshes_only_a_manifest_owned_linux_service(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_install_refresh_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Linux")
    path.parent.mkdir(parents=True)
    path.write_text(module.render_service(home, "Linux"), encoding="utf-8")
    module.record_emitted_file(path, "daemon-service", home)
    commands = []
    monkeypatch.setattr(module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(module, "_run", lambda command, apply: commands.append((command, apply)))

    assert module.install(home, apply=True) == path
    assert commands == [
        (["systemctl", "--user", "daemon-reload"], True),
        (["systemctl", "--user", "enable", "--now", "ai.elefante.daemon"], True),
        (["systemctl", "--user", "try-restart", "ai.elefante.daemon"], True),
    ]
    assert module.is_unchanged_emitted_file(path, home)


def test_daemon_install_refreshes_launchd_without_failing_on_an_absent_job(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_install_launchd_refresh_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Darwin")
    path.parent.mkdir(parents=True)
    path.write_text(module.render_service(home, "Darwin"), encoding="utf-8")
    module.record_emitted_file(path, "daemon-service", home)
    commands = []
    monkeypatch.setattr(module.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(module, "_run_optional", lambda command, apply: commands.append(("optional", command, apply)))
    monkeypatch.setattr(module, "_run", lambda command, apply: commands.append(("required", command, apply)))

    module.install(home, apply=False)

    assert commands == [
        ("optional", ["launchctl", "bootout", f"gui/{module.os.getuid()}", str(path)], False),
        ("required", ["launchctl", "bootstrap", f"gui/{module.os.getuid()}", str(path)], False),
    ]


def test_doctor_reports_ready_only_when_runtime_and_daemon_are_healthy(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_report_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    matrix = repo / "agents" / "manifests"
    matrix.mkdir(parents=True)
    (matrix / "ide-integration.yaml").write_text(
        "surfaces:\n  - id: codex\n    status: compatible\n  - id: preview-host\n    status: planned-v2.12\n  - id: openclaw\n    status: community\n",
        encoding="utf-8",
    )

    home = tmp_path / "home"
    manifest = _write_customer_runtime_identity(repo, home, "9.9.9")
    _add_recall_routing_surface(manifest, home)

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: {"codex"},
        surface_inspector=lambda _: {"codex"},
        recall_inspector=_ready_recall_inspection,
    )

    assert report["ready"] is True
    assert report["customer_ready"] is True
    assert report["diagnostics"] == []
    assert report["integrations"] == {
        "compatible": ["codex"],
        "preview": ["preview-host"],
        "community": ["generic-mcp-client", "openclaw"],
    }


def _add_recall_routing_surface(manifest: Path, home: Path) -> None:
    payload = json.loads(manifest.read_text(encoding="utf-8"))
    payload["files"][str(home / ".codex" / "AGENTS.md")] = {
        "surface": "codex-recall-routing"
    }
    manifest.write_text(json.dumps(payload), encoding="utf-8")


def test_doctor_requires_live_recall_when_installer_owns_routing(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_recall_ready_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    venv_python = repo / ".venv" / "bin" / "python"
    venv_python.write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = _write_customer_runtime_identity(repo, home, "2.12.2")
    _add_recall_routing_surface(manifest, home)
    calls = []

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: {"codex"},
        surface_inspector=lambda _: {"codex"},
        recall_inspector=lambda root, python: calls.append((root, python))
        or {
            "handshake_ready": True,
            "tool_count": 17,
            "tool_present": True,
            "annotations_read_only": True,
            "probe_status": "no_match",
            "probe_read_only": True,
            "recall_ready": True,
            "diagnostic": None,
            "context": "must not be copied into doctor output",
        },
    )

    assert calls == [(repo, venv_python)]
    assert report["customer_ready"] is True
    assert report["recall"] == {
        "required": True,
        "handshake_ready": True,
        "tool_count": 17,
        "tool_present": True,
        "annotations_read_only": True,
        "probe_status": "no_match",
        "probe_read_only": True,
        "ready": True,
        "diagnostic": None,
    }
    assert "context" not in report["recall"]


def test_doctor_rejects_routed_customer_when_recall_tool_is_missing(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_recall_missing_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = _write_customer_runtime_identity(repo, home, "2.12.2")
    _add_recall_routing_surface(manifest, home)

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: {"codex"},
        surface_inspector=lambda _: {"codex"},
        recall_inspector=lambda *_: {
            "handshake_ready": True,
            "tool_count": 16,
            "tool_present": False,
            "annotations_read_only": False,
            "probe_status": None,
            "probe_read_only": False,
            "recall_ready": False,
            "diagnostic": "recall_tool_missing",
        },
    )

    assert report["ready"] is True
    assert report["customer_ready"] is False
    assert report["recall"]["ready"] is False
    assert "recall_tool_missing" in report["customer_diagnostics"]


def test_doctor_rejects_installer_owned_recall_routing_that_is_not_active(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_recall_route_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = _write_customer_runtime_identity(repo, home, "2.12.2")
    _add_recall_routing_surface(manifest, home)

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: set(),
        surface_inspector=lambda _: set(),
        recall_inspector=lambda *_: {
            "handshake_ready": True,
            "tool_count": 17,
            "tool_present": True,
            "annotations_read_only": True,
            "probe_status": "no_match",
            "probe_read_only": True,
            "recall_ready": True,
            "diagnostic": None,
        },
    )

    assert report["ready"] is True
    assert report["recall"]["ready"] is True
    assert report["customer_ready"] is False
    assert "codex_recall_routing_unverified" in report["customer_diagnostics"]


def test_client_doctor_uses_runtime_host_contract_without_developer_manifest(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_client_report_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = _write_customer_runtime_identity(repo, home, "2.12.2")
    _add_recall_routing_surface(manifest, home)

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: {"codex"},
        surface_inspector=lambda _: {"codex"},
        recall_inspector=_ready_recall_inspection,
    )

    assert report["ready"] is True
    assert report["customer_ready"] is True
    assert report["diagnostics"] == []
    assert report["integrations"]["compatible"] == sorted(module.SUPPORTED_HOSTS)


def test_doctor_rejects_legacy_customer_identity_without_provenance(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_legacy_identity_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    (repo / "src").mkdir()
    (repo / "src" / "__init__.py").write_text(
        '__version__ = "2.12.2"\n',
        encoding="utf-8",
    )
    home = tmp_path / "home"
    manifest = home / ".elefante" / "install-manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        json.dumps(
            {
                "schema_version": 2,
                "files": {
                    str(home / ".codex" / "AGENTS.md"): {
                        "surface": "codex-recall-routing"
                    }
                },
                "commands": {},
                "runtime": {
                    "app_root": str(repo),
                    "data_root": str(home / ".elefante" / "data"),
                    "scope": "customer",
                    "version": "2.12.2",
                },
            }
        ),
        encoding="utf-8",
    )

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: {"codex"},
        surface_inspector=lambda _: {"codex"},
        recall_inspector=_ready_recall_inspection,
    )

    assert report["ready"] is True
    assert report["customer_ready"] is False
    assert report["customer_diagnostics"] == ["runtime_provenance_missing"]


def test_doctor_rejects_runtime_and_payload_identity_mismatch(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_identity_mismatch_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    home = tmp_path / "home"
    _write_customer_runtime_identity(repo, home, "2.12.2")
    payload_identity = json.loads(
        (repo / "elefante-build.json").read_text(encoding="utf-8")
    )
    payload_identity["source_commit"] = "b" * 40
    (repo / "elefante-build.json").write_text(
        json.dumps(payload_identity),
        encoding="utf-8",
    )

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: set(),
        surface_inspector=lambda _: set(),
    )

    assert report["customer_ready"] is False
    assert "runtime_build_identity_mismatch" in report["customer_diagnostics"]


def test_doctor_reports_missing_runtime_and_invalid_manifest_without_mutating_it(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_diagnostics_module")
    repo = tmp_path / "repo"
    (repo / "agents" / "manifests").mkdir(parents=True)
    (repo / "agents" / "manifests" / "ide-integration.yaml").write_text("surfaces: []\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = home / ".elefante" / "install-manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text("not json", encoding="utf-8")

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {"daemon_health": False, "service_runtime": "inactive"},
        host_detector=lambda **_: set(),
        surface_inspector=lambda _: set(),
    )

    assert report["ready"] is False
    assert set(report["diagnostics"]) == {
        "install_manifest_invalid",
        "repository_venv_missing",
        "repository_config_missing",
        "daemon_unreachable",
    }
    assert manifest.read_text(encoding="utf-8") == "not json"


def test_doctor_reports_owned_surfaces_without_exposing_host_commands(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_owned_surfaces_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    matrix = repo / "agents" / "manifests"
    matrix.mkdir(parents=True)
    (matrix / "ide-integration.yaml").write_text("surfaces: []\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = home / ".elefante" / "install-manifest.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(
        '{"files":{"/private/config":{"surface":"gemini"}},'
        '"commands":{"openclaw:elefante":{"surface":"openclaw",'
        '"add":["secret-command"]}}}',
        encoding="utf-8",
    )

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {"daemon_health": True, "service_runtime": "active"},
        host_detector=lambda **_: set(),
        surface_inspector=lambda _: set(),
    )
    rendered = module._render_text(report)

    assert report["installer_ownership"]["configured_surfaces"] == ["gemini", "openclaw"]
    assert "configured_surfaces=gemini,openclaw" in rendered
    assert "secret-command" not in rendered
    assert "/private/config" not in rendered


def test_doctor_cli_uses_readiness_for_its_exit_code_and_json_output(monkeypatch, capsys):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_cli_module")
    report = {
        "ready": False,
        "customer_ready": False,
        "repository": "/repo",
        "runtime": {"venv_python_exists": True, "config_exists": True},
        "daemon": {"daemon_health": False, "service_runtime": "inactive"},
        "installer_ownership": {"files": 0, "host_registrations": 0, "configured_surfaces": []},
        "host_coverage": {"detected": [], "verified": [], "uncovered": []},
        "integrations": {"compatible": [], "preview": [], "community": []},
        "diagnostics": ["daemon_unreachable"],
        "customer_diagnostics": ["runtime_installation_unrecorded"],
    }
    monkeypatch.setattr(module, "build_report", lambda: report)

    assert module.main(["--json"]) == 1
    assert __import__("json").loads(capsys.readouterr().out)["diagnostics"] == ["daemon_unreachable"]


def test_doctor_reports_uncovered_host_without_failing_a_connected_one(tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/doctor.py", "doctor_host_coverage_module")
    repo = tmp_path / "repo"
    (repo / ".venv" / "bin").mkdir(parents=True)
    (repo / ".venv" / "bin" / "python").write_text("", encoding="utf-8")
    (repo / "config.yaml").write_text("app_name: elefante\n", encoding="utf-8")
    matrix = repo / "agents" / "manifests"
    matrix.mkdir(parents=True)
    (matrix / "ide-integration.yaml").write_text("surfaces: []\n", encoding="utf-8")
    home = tmp_path / "home"
    manifest = _write_customer_runtime_identity(repo, home, "9.9.9")
    _add_recall_routing_surface(manifest, home)

    report = module.build_report(
        repo_root=repo,
        home=home,
        service_inspector=lambda _: {
            "daemon_health": True,
            "service_runtime": "active",
            "service_file_ownership": "owned",
        },
        host_detector=lambda **_: {"codex", "cursor"},
        surface_inspector=lambda _: {"codex"},
        recall_inspector=_ready_recall_inspection,
    )

    assert report["ready"] is True
    assert report["customer_ready"] is True
    assert report["host_coverage"] == {
        "detected": ["codex", "cursor"],
        "verified": ["codex"],
        "uncovered": ["cursor"],
        # No host is mandatory, so nothing is "required"; a detected host the
        # customer did not connect is reported, but never fails readiness.
        "certified_required": [],
        "certified_verified": [],
        "certified_uncovered": [],
        "compatibility_uncovered": ["cursor"],
    }
    assert report["customer_diagnostics"] == []


def test_vscode_adapter_uses_transport_only_bridge(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_bridge_module")
    target = tmp_path / "mcp-config.json"

    assert module.configure_copilot_mcp_config(
        target, tmp_path, "/tmp/python", manifest_home=tmp_path / "home"
    )
    document = __import__("json").loads(target.read_text(encoding="utf-8"))
    # The Copilot harness reads `mcpServers`; the deprecated editor file used `servers`.
    assert "servers" not in document
    server = document["mcpServers"]["elefante"]
    assert server["type"] == "stdio"
    assert server["args"] == ["-m", "src.mcp.stdio_bridge"]
    assert server["env"]["ELEFANTE_DAEMON_URL"] == "http://127.0.0.1:8765/mcp/"
    assert server["env"]["ELEFANTE_CLIENT_TOOL"] == "vscode-copilot"
    assert server["tools"] == ["*"]


def test_vscode_adapter_requires_explicit_manifest_home(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_manifest_scope_module")

    with pytest.raises(TypeError, match="manifest_home"):
        module.configure_copilot_mcp_config(tmp_path / "mcp-config.json", tmp_path, "/tmp/python")

    assert not (tmp_path / "mcp-config.json").exists()


def test_vscode_adapter_preserves_a_user_owned_elefante_entry(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_ownership_module")
    target = tmp_path / "mcp-config.json"
    home = tmp_path / "home"
    original = {"mcpServers": {"elefante": {"command": "user"}}}
    target.write_text(__import__("json").dumps(original), encoding="utf-8")

    assert not module.configure_copilot_mcp_config(target, tmp_path, "/tmp/python", manifest_home=home)
    assert __import__("json").loads(target.read_text(encoding="utf-8")) == original
    assert not (home / ".elefante" / "install-manifest.json").exists()


def test_customer_vscode_adapter_adopts_a_legacy_elefante_runtime(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_legacy_module")
    target = tmp_path / "mcp-config.json"
    home = tmp_path / "home"
    target.write_text(
        '{"mcpServers":{"elefante":{"command":"/old/python","args":["-m","src.mcp.server"]}}}',
        encoding="utf-8",
    )

    assert module.configure_copilot_mcp_config(
        target,
        tmp_path / "stable",
        "/stable/python",
        manifest_home=home,
        adopt_legacy=True,
    )
    entry = __import__("json").loads(target.read_text(encoding="utf-8"))["mcpServers"]["elefante"]
    assert entry["command"] == "/stable/python"
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]


def test_customer_vscode_adapter_does_not_adopt_a_foreign_named_server(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_foreign_module")
    target = tmp_path / "mcp-config.json"
    original = {"mcpServers": {"elefante": {"command": "user", "args": ["serve"]}}}
    target.write_text(__import__("json").dumps(original), encoding="utf-8")

    assert not module.configure_copilot_mcp_config(
        target,
        tmp_path / "stable",
        "/stable/python",
        manifest_home=tmp_path / "home",
        adopt_legacy=True,
    )
    assert __import__("json").loads(target.read_text(encoding="utf-8")) == original


def test_vscode_adapter_targets_the_copilot_file_and_honours_copilot_home(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_copilot_home_module")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("COPILOT_HOME", raising=False)
    assert module.get_copilot_config_path() == tmp_path / ".copilot" / "mcp-config.json"
    monkeypatch.setenv("COPILOT_HOME", str(tmp_path / "elsewhere"))
    assert module.get_copilot_config_path() == tmp_path / "elsewhere" / "mcp-config.json"


def _vscode_darwin(monkeypatch, module, home):
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.delenv("COPILOT_HOME", raising=False)
    monkeypatch.setattr(module.os, "name", "posix")
    monkeypatch.setattr(module.os, "uname", lambda: type("Uname", (), {"sysname": "Darwin"})())
    legacy_dir = home / "Library" / "Application Support" / "Code" / "User"
    legacy_dir.mkdir(parents=True)
    return legacy_dir / "mcp.json"


def test_vscode_adapter_retires_only_its_own_entry_from_the_deprecated_file(monkeypatch, tmp_path):
    """An old install wrote `servers.elefante` to mcp.json; the new write must not leave a duplicate."""
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_retire_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "vscode_retire_manifest")
    home = tmp_path / "home"
    legacy = _vscode_darwin(monkeypatch, module, home)
    legacy.write_text(
        json.dumps(
            {
                "servers": {
                    "other": {"command": "other"},
                    "elefante": {"command": "/old/python", "args": ["-m", "src.mcp.stdio_bridge"]},
                }
            }
        ),
        encoding="utf-8",
    )
    manifest.record_emitted_json_entry(
        legacy, "vscode-copilot", ("servers", "elefante"), created=False, home=home
    )

    assert module.configure_mcp(["--host", "vscode-copilot"])

    new = json.loads((home / ".copilot" / "mcp-config.json").read_text(encoding="utf-8"))
    assert "elefante" in new["mcpServers"]
    assert json.loads(legacy.read_text(encoding="utf-8")) == {"servers": {"other": {"command": "other"}}}


def test_vscode_adapter_leaves_a_user_edited_deprecated_entry_alone(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_keep_module")
    home = tmp_path / "home"
    legacy = _vscode_darwin(monkeypatch, module, home)
    original = {"servers": {"elefante": {"command": "my-own-server", "args": ["serve"]}}}
    legacy.write_text(json.dumps(original), encoding="utf-8")

    assert module.configure_mcp(["--host", "vscode-copilot", "--adopt-legacy-elefante"])

    assert json.loads(legacy.read_text(encoding="utf-8")) == original


def test_host_selection_keeps_adapter_families_isolated():
    module = _load_module(ROOT / "scripts/setup/host_selection.py", "host_selection_module")

    selected = module.normalize_selected_hosts(["cursor", "codex"])

    assert module.select_family(selected, module.JSON_HOSTS) == {"cursor"}
    assert module.select_family(selected, module.CLI_HOSTS) == {"codex"}
    assert module.select_family(selected, module.VSCODE_FAMILY) == set()
    assert module.select_family(None, module.JSON_HOSTS) is None


def test_vscode_adapter_filters_paths_to_selected_host(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "vscode_selection_module")
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setattr(module.os, "name", "posix")
    monkeypatch.setattr(module.os, "uname", lambda: type("Uname", (), {"sysname": "Darwin"})())

    vscode_paths = module.get_settings_paths({"vscode-copilot"})
    bob_paths = module.get_settings_paths({"bob"})

    assert vscode_paths
    assert all(module._host_for_path(path) == "vscode-copilot" for path in vscode_paths)
    assert bob_paths
    assert all(module._host_for_path(path) == "bob" for path in bob_paths)


def test_antigravity_adapter_preserves_a_user_owned_elefante_entry(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_antigravity.py", "antigravity_ownership_module")
    target = tmp_path / "mcp_config.json"
    original = {"mcpServers": {"elefante": {"command": "user"}}}
    target.write_text(__import__("json").dumps(original), encoding="utf-8")
    monkeypatch.setattr(module, "get_antigravity_config_path", lambda: target)

    assert not module.configure_mcp([])
    assert __import__("json").loads(target.read_text(encoding="utf-8")) == original


def test_antigravity_adapter_writes_the_documented_global_file_without_a_backup(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_antigravity.py", "antigravity_clean_write_module")
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))

    # The documented global file for the App, IDE, and CLI, not the old path.
    assert module.get_antigravity_config_path() == home / ".gemini" / "config" / "mcp_config.json"
    assert module.configure_mcp([])

    target = home / ".gemini" / "config" / "mcp_config.json"
    entry = json.loads(target.read_text(encoding="utf-8"))["mcpServers"]["elefante"]
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]
    assert entry["env"]["ELEFANTE_CLIENT_TOOL"] == "antigravity"
    # Antigravity's documented schema has no approval list; it must not be written.
    assert "alwaysAllow" not in entry
    assert not target.with_suffix(".json.bak").exists()
    assert not (home / ".gemini" / "antigravity" / "mcp_config.json").exists()


def test_antigravity_adapter_retires_its_entry_from_the_old_path(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_antigravity.py", "antigravity_retire_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "antigravity_retire_manifest")
    home = tmp_path / "home"
    old = home / ".gemini" / "antigravity" / "mcp_config.json"
    old.parent.mkdir(parents=True)
    old.write_text(
        json.dumps({"mcpServers": {"other": {"command": "other"}, "elefante": {"command": "/old/python", "args": ["-m", "src.mcp.stdio_bridge"]}}}),
        encoding="utf-8",
    )
    manifest.record_emitted_json_entry(
        old, "antigravity", ("mcpServers", "elefante"), created=False, home=home
    )
    monkeypatch.setenv("HOME", str(home))

    assert module.configure_mcp([])

    assert json.loads(old.read_text(encoding="utf-8")) == {"mcpServers": {"other": {"command": "other"}}}
    assert (home / ".gemini" / "config" / "mcp_config.json").is_file()


def test_antigravity_adapter_keeps_a_user_edited_old_entry(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_antigravity.py", "antigravity_keep_old_module")
    home = tmp_path / "home"
    old = home / ".gemini" / "antigravity" / "mcp_config.json"
    old.parent.mkdir(parents=True)
    original = {"mcpServers": {"elefante": {"command": "my-own", "args": ["serve"]}}}
    old.write_text(json.dumps(original), encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    assert module.configure_mcp(["--adopt-legacy-elefante"])

    assert json.loads(old.read_text(encoding="utf-8")) == original


def test_antigravity_adapter_adopts_a_legacy_runtime_only_when_asked(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_antigravity.py", "antigravity_adopt_module")
    home = tmp_path / "home"
    target = home / ".gemini" / "config" / "mcp_config.json"
    target.parent.mkdir(parents=True)
    legacy = {"mcpServers": {"elefante": {"command": "/old/python", "args": ["-m", "src.mcp.server"]}}}
    target.write_text(json.dumps(legacy), encoding="utf-8")
    monkeypatch.setenv("HOME", str(home))

    assert not module.configure_mcp([])
    assert json.loads(target.read_text(encoding="utf-8")) == legacy
    assert module.configure_mcp(["--adopt-legacy-elefante"])
    assert json.loads(target.read_text(encoding="utf-8"))["mcpServers"]["elefante"]["args"] == [
        "-m",
        "src.mcp.stdio_bridge",
    ]


def test_bob_adapter_preserves_a_user_owned_elefante_entry(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "bob_ownership_module")
    target = tmp_path / "mcp_settings.json"
    original = {"mcpServers": {"elefante": {"command": "user"}}}
    target.write_text(__import__("json").dumps(original), encoding="utf-8")
    monkeypatch.setattr(module, "get_mcp_json_paths", lambda *_: [])
    monkeypatch.setattr(module, "get_settings_paths", lambda *_: [target])

    assert module.configure_mcp(["--vscode", "chat-settings"])
    assert __import__("json").loads(target.read_text(encoding="utf-8")) == original


def test_bob_adapter_creates_the_user_global_registry_for_a_detected_host(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_vscode_bob.py", "bob_global_module")
    home = tmp_path / "home"
    (home / ".bob").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))

    assert module.configure_mcp(["--host", "bob"])

    target = home / ".bob" / "settings" / "mcp_settings.json"
    entry = json.loads(target.read_text(encoding="utf-8"))["mcpServers"]["elefante"]
    assert entry["env"]["ELEFANTE_CLIENT_TOOL"] == "ibm-bob"
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "bob_global_manifest")
    assert manifest.configured_surfaces(home) == {"ibm-bob"}


def test_cursor_kiro_and_gemini_adapters_preserve_other_servers_and_emit_provenance(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "cursor_kiro_bridge_module")
    home = tmp_path / "home"
    cursor = home / ".cursor" / "mcp.json"
    kiro = home / ".kiro" / "settings" / "mcp.json"
    gemini = home / ".gemini" / "settings.json"
    cursor.parent.mkdir(parents=True)
    (home / ".kiro").mkdir(parents=True)
    (home / ".gemini").mkdir(parents=True)
    for config in (cursor, kiro, gemini):
        config.parent.mkdir(parents=True, exist_ok=True)
        config.write_text('{"mcpServers":{"other":{"command":"other"}}}', encoding="utf-8")

    result = module.configure_detected_hosts(
        tmp_path,
        "/tmp/python",
        home=home,
        which=lambda binary: "/tmp/gemini" if binary == "gemini" else None,
    )

    assert result == {"cursor": True, "kiro": True, "gemini": True}
    for config, tool in ((cursor, "cursor"), (kiro, "kiro"), (gemini, "gemini")):
        servers = __import__("json").loads(config.read_text(encoding="utf-8"))["mcpServers"]
        assert servers["other"] == {"command": "other"}
        assert servers["elefante"]["args"] == ["-m", "src.mcp.stdio_bridge"]
        assert servers["elefante"]["env"]["ELEFANTE_CLIENT_TOOL"] == tool
        if tool == "gemini":
            assert "disabled" not in servers["elefante"]

    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "cursor_kiro_manifest_module")
    removed, preserved = manifest.remove_unchanged_files(home=home, apply=True)
    assert set(removed) == {cursor, kiro, gemini}
    assert preserved == []
    for config in (cursor, kiro, gemini):
        assert __import__("json").loads(config.read_text(encoding="utf-8")) == {
            "mcpServers": {"other": {"command": "other"}}
        }


def test_cline_adapter_writes_only_the_documented_settings_entry(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "cline_adapter_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "cline_adapter_manifest")
    home = tmp_path / "home"
    settings = home / ".cline" / "data" / "settings" / "cline_mcp_settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text('{"mcpServers":{"other":{"command":"other"}}}', encoding="utf-8")

    result = module.configure_detected_hosts(
        tmp_path, "/tmp/python", home=home, selected={"cline"}
    )

    assert result == {"cline": True}
    servers = json.loads(settings.read_text(encoding="utf-8"))["mcpServers"]
    assert servers["other"] == {"command": "other"}
    entry = servers["elefante"]
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]
    assert entry["env"]["ELEFANTE_CLIENT_TOOL"] == "cline"
    assert entry["disabled"] is False
    # Cline's documented server shape has no `cwd`, and PYTHONPATH already
    # resolves the module.
    assert "cwd" not in entry
    assert manifest.configured_surfaces(home) == {"cline"}
    removed, preserved = manifest.remove_unchanged_files(home=home, apply=True)
    assert removed == [settings]
    assert json.loads(settings.read_text(encoding="utf-8")) == {
        "mcpServers": {"other": {"command": "other"}}
    }


def test_cline_adapter_does_nothing_when_cline_is_not_installed(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "cline_absent_module")
    home = tmp_path / "home"
    home.mkdir()

    assert module.configure_detected_hosts(tmp_path, "/tmp/python", home=home, selected={"cline"}) == {}
    assert not (home / ".cline").exists()


def test_cline_adapter_leaves_a_user_owned_entry_untouched(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "cline_owned_module")
    home = tmp_path / "home"
    settings = home / ".cline" / "data" / "settings" / "cline_mcp_settings.json"
    settings.parent.mkdir(parents=True)
    original = {"mcpServers": {"elefante": {"command": "user"}}}
    settings.write_text(json.dumps(original), encoding="utf-8")

    result = module.configure_detected_hosts(tmp_path, "/tmp/python", home=home, selected={"cline"})

    assert result == {"cline": False}
    assert json.loads(settings.read_text(encoding="utf-8")) == original


def test_pi_adapter_writes_only_its_entry_and_omits_fields_pi_ignores(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "pi_adapter_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "pi_adapter_manifest")
    home = tmp_path / "home"
    config = home / ".pi" / "agent" / "mcp.json"
    config.parent.mkdir(parents=True)
    config.write_text(
        '{"$schema":"x","mcpServers":{"other":{"command":"other","enabled":false}}}',
        encoding="utf-8",
    )

    result = module.configure_detected_hosts(tmp_path, "/tmp/python", home=home, selected={"pi"})

    assert result == {"pi": True}
    document = json.loads(config.read_text(encoding="utf-8"))
    assert document["$schema"] == "x"
    assert document["mcpServers"]["other"] == {"command": "other", "enabled": False}
    entry = document["mcpServers"]["elefante"]
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]
    assert entry["env"]["ELEFANTE_CLIENT_TOOL"] == "pi"
    # Pi's switch is `enabled`, and PYTHONPATH already resolves the module.
    assert "disabled" not in entry
    assert "cwd" not in entry
    assert manifest.configured_surfaces(home) == {"pi"}
    removed, preserved = manifest.remove_unchanged_files(home=home, apply=True)
    assert removed == [config]
    assert json.loads(config.read_text(encoding="utf-8")) == {
        "$schema": "x",
        "mcpServers": {"other": {"command": "other", "enabled": False}},
    }
    # Pi's project file is never written.
    assert not (home / ".pi" / "mcp.json").exists()


def test_pi_adapter_does_nothing_when_pi_is_not_installed(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "pi_absent_module")
    home = tmp_path / "home"
    home.mkdir()

    assert module.configure_detected_hosts(tmp_path, "/tmp/python", home=home, selected={"pi"}) == {}
    assert list(home.iterdir()) == []


def test_pi_adapter_leaves_a_user_owned_entry_and_a_malformed_file_untouched(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "pi_owned_module")
    home = tmp_path / "home"
    config = home / ".pi" / "agent" / "mcp.json"
    config.parent.mkdir(parents=True)
    original = {"mcpServers": {"elefante": {"command": "user"}}}
    config.write_text(json.dumps(original), encoding="utf-8")

    assert module.configure_detected_hosts(tmp_path, "/tmp/python", home=home, selected={"pi"}) == {
        "pi": False
    }
    assert json.loads(config.read_text(encoding="utf-8")) == original

    config.write_text("{not json", encoding="utf-8")
    assert module.configure_detected_hosts(tmp_path, "/tmp/python", home=home, selected={"pi"}) == {
        "pi": False
    }
    assert config.read_text(encoding="utf-8") == "{not json"


def test_pi_is_detected_by_its_folder_or_its_cli(tmp_path):
    hosts = _load_module(ROOT / "scripts/setup/host_selection.py", "pi_detect_module")
    folder_home = tmp_path / "with-folder"
    (folder_home / ".pi" / "agent").mkdir(parents=True)
    bare_home = tmp_path / "bare"
    bare_home.mkdir()

    def detect(home, which=lambda _name: None):
        return hosts.detect_supported_hosts(home=home, system="Darwin", which=which, applications=())

    assert detect(folder_home) == {"pi"}
    assert detect(bare_home) == set()
    assert detect(bare_home, which=lambda name: "/usr/bin/pi" if name == "pi" else None) == {"pi"}
    assert hosts.HOST_LABELS["pi"] == "Pi"



def test_hermes_registration_uses_non_interactive_config_commands(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "hermes_commands_module")

    get, add, remove = module.host_commands("hermes", "/app/hermes", tmp_path, "/tmp/python")

    assert get == ["/app/hermes", "config", "get", "mcp_servers.elefante"]
    assert remove == ["/app/hermes", "config", "unset", "mcp_servers.elefante"]
    assert add[:4] == ["/app/hermes", "config", "set", "mcp_servers.elefante"]
    entry = json.loads(add[4])
    assert entry["command"] == "/tmp/python"
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]
    assert entry["env"]["ELEFANTE_CLIENT_TOOL"] == "hermes"
    assert entry["enabled"] is True
    # `hermes mcp add` prompts and cancels without a terminal, so it is never used.
    assert "mcp" not in add


def test_hermes_registration_round_trips_and_uninstalls_by_fingerprint(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "hermes_roundtrip_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "hermes_roundtrip_manifest")
    state = {"entry": None}

    def runner(command, **_):
        if command[1:3] == ["config", "get"]:
            if state["entry"] is None:
                return subprocess.CompletedProcess(command, 1, stdout="")
            return subprocess.CompletedProcess(command, 0, stdout=state["entry"])
        if command[1:3] == ["config", "set"]:
            state["entry"] = command[4]
            return subprocess.CompletedProcess(command, 0, stdout="")
        if command[1:3] == ["config", "unset"]:
            state["entry"] = None
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    home = tmp_path / "home"
    assert module.configure_cli_host(
        "hermes", "/app/hermes", tmp_path, "/tmp/python", home=home, runner=runner
    ) == "configured"
    assert state["entry"] is not None
    assert manifest.configured_surfaces(home, runner=runner) == {"hermes"}
    removed, preserved = manifest.remove_unchanged_host_commands(home=home, apply=True, runner=runner)
    assert removed == ["hermes:elefante"]
    assert preserved == []
    assert state["entry"] is None


def test_hermes_registration_never_replaces_a_user_entry(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "hermes_existing_module")
    calls = []

    def runner(command, **_):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="command: my-own-server\n")

    result = module.configure_cli_host(
        "hermes", "/app/hermes", tmp_path, "/tmp/python", home=tmp_path / "home", runner=runner
    )

    assert result == "already-present"
    assert calls == [["/app/hermes", "config", "get", "mcp_servers.elefante"]]


_FAKE_GROK = """#!{python}
import json, sys
STATE = {state!r}
args = sys.argv[1:]
servers = json.load(open(STATE))
if args[:3] == ["mcp", "list", "--json"]:
    print(json.dumps(servers))
elif args[:2] == ["mcp", "add"]:
    rest, scope, env, name, command, i = args[2:], "user", {{}}, None, [], 0
    while i < len(rest):
        if rest[i] == "--scope":
            scope = rest[i + 1]; i += 2
        elif rest[i] == "--env":
            key, _, value = rest[i + 1].partition("="); env[key] = value; i += 2
        elif name is None:
            name = rest[i]; i += 1
        elif rest[i] == "--":
            command = rest[i + 1:]; break
        else:
            i += 1
    # Like grok 1.0.62: a same-named entry in the same scope is replaced silently.
    servers = [s for s in servers if not (s["name"] == name and s["scope"] == scope)]
    servers.append({{"name": name, "scope": scope, "command": command[0],
                    "args": command[1:], "env": env, "enabled": True}})
    json.dump(servers, open(STATE, "w"))
elif args[:2] == ["mcp", "remove"]:
    name = args[2]
    scope = args[args.index("--scope") + 1] if "--scope" in args else None
    kept = [s for s in servers if not (s["name"] == name and scope in (None, s["scope"]))]
    if len(kept) == len(servers):
        sys.exit(1)
    json.dump(kept, open(STATE, "w"))
else:
    sys.exit(2)
"""


def _fake_grok(tmp_path):
    """A `grok` stand-in with 1.0.62 behaviour, keeping its servers in a JSON file."""
    state = tmp_path / "grok-state.json"
    state.write_text("[]", encoding="utf-8")
    script = tmp_path / "grok"
    script.write_text(
        _FAKE_GROK.format(python=sys.executable, state=str(state)), encoding="utf-8"
    )
    script.chmod(0o755)
    return script, state


def _user_server(name="elefante", command="/mine", scope="user"):
    return {
        "name": name,
        "scope": scope,
        "command": command,
        "args": [],
        "env": {},
        "enabled": True,
    }


def test_grok_registration_names_the_user_scope_for_write_and_remove(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "grok_commands_module")

    get, add, remove = module.host_commands("grok", "/h/.grok/bin/grok", tmp_path, "/tmp/python")

    assert get[:2] == ["/tmp/python", "-c"]
    assert get[-1] == "/h/.grok/bin/grok"
    assert add[:5] == ["/h/.grok/bin/grok", "mcp", "add", "--scope", "user"]
    assert add[-5:] == ["elefante", "--", "/tmp/python", "-m", "src.mcp.stdio_bridge"]
    assert "ELEFANTE_CLIENT_TOOL=grok" in add
    assert "src.mcp.server" not in add
    assert remove == ["/h/.grok/bin/grok", "mcp", "remove", "elefante", "--scope", "user"]


def test_grok_fingerprint_separates_absent_from_unreadable_and_ignores_project_entries(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "grok_get_module")
    fake, state = _fake_grok(tmp_path)
    get, _, _ = module.host_commands("grok", str(fake), tmp_path, sys.executable)

    def run(command=get):
        return subprocess.run(command, capture_output=True, text=True, check=False)

    assert run().returncode == 1  # no entry at all: absent
    state.write_text(json.dumps([_user_server(scope="project")]), encoding="utf-8")
    assert run().returncode == 1  # a project entry never stands in for ours
    state.write_text(json.dumps([_user_server(command="/mine")]), encoding="utf-8")
    found = run()
    assert found.returncode == 0
    assert json.loads(found.stdout)["command"] == "/mine"
    state.write_text(json.dumps([_user_server(), _user_server()]), encoding="utf-8")
    assert run().returncode == 2  # ambiguous is unreadable, never absent

    for body in ("#!/bin/sh\necho junk\n", "#!/bin/sh\nexit 3\n", "#!/bin/sh\necho '{}'\n"):
        broken = tmp_path / "broken"
        broken.write_text(body, encoding="utf-8")
        broken.chmod(0o755)
        bad_get, _, _ = module.host_commands("grok", str(broken), tmp_path, sys.executable)
        assert run(bad_get).returncode == 2, body



def test_grok_registration_round_trips_and_keeps_other_servers(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "grok_roundtrip_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "grok_roundtrip_manifest")
    fake, state = _fake_grok(tmp_path)
    state.write_text(json.dumps([_user_server("other", "/bin/other")]), encoding="utf-8")
    home = tmp_path / "home"

    def listed():
        return sorted((s["name"], s["scope"]) for s in json.loads(state.read_text()))

    assert module.configure_cli_host(
        "grok", str(fake), tmp_path, sys.executable, home=home
    ) == "configured"
    assert listed() == [("elefante", "user"), ("other", "user")]
    entry = next(s for s in json.loads(state.read_text()) if s["name"] == "elefante")
    assert entry["env"]["ELEFANTE_CLIENT_TOOL"] == "grok"
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]
    assert manifest.configured_surfaces(home) == {"grok"}

    # A server the user adds afterwards must not block removing ours.
    servers = json.loads(state.read_text())
    servers.append(_user_server("later", "/bin/later"))
    state.write_text(json.dumps(servers), encoding="utf-8")
    removed, preserved = manifest.remove_unchanged_host_commands(home=home, apply=True)

    assert removed == ["grok:elefante"]
    assert preserved == []
    assert listed() == [("later", "user"), ("other", "user")]
    assert not manifest.manifest_path(home).exists()


def test_grok_registration_never_replaces_a_user_entry(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "grok_existing_module")
    fake, state = _fake_grok(tmp_path)
    original = [_user_server("elefante", "/my-own-server")]
    state.write_text(json.dumps(original), encoding="utf-8")
    home = tmp_path / "home"

    result = module.configure_cli_host("grok", str(fake), tmp_path, sys.executable, home=home)

    assert result == "already-present"
    assert json.loads(state.read_text()) == original
    assert not (home / ".elefante" / "install-manifest.json").exists()


def test_grok_registration_writes_nothing_when_the_server_list_is_unreadable(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "grok_unreadable_module")
    calls = []

    def runner(command, **_):
        calls.append(command)
        return subprocess.CompletedProcess(command, 2, stdout="")

    result = module.configure_cli_host(
        "grok", "/app/grok", tmp_path, "/tmp/python", home=tmp_path / "home", runner=runner
    )

    assert result == "failed"
    # Only the fingerprint read ran: `grok mcp add` would have replaced an entry
    # it could not see.
    assert len(calls) == 1
    assert "add" not in calls[0]


def test_grok_cli_is_found_in_the_home_folder_when_path_is_minimal(tmp_path):
    hosts = _load_module(ROOT / "scripts/setup/host_selection.py", "grok_detect_module")
    home = tmp_path / "home"
    binary = home / ".grok" / "bin" / "grok"
    binary.parent.mkdir(parents=True)
    binary.write_text("#!/bin/sh\n", encoding="utf-8")
    binary.chmod(0o755)

    assert hosts.detect_supported_hosts(
        home=home, system="Darwin", which=lambda _name: None, applications=()
    ) == {"grok"}
    assert hosts.host_executable(
        "grok", "grok", applications=(), which=lambda _name: "/usr/bin/grok", home=home
    ) == str(binary)
    # Without the home-folder binary, PATH is the only source.
    assert hosts.host_executable(
        "grok",
        "grok",
        applications=(),
        which=lambda _name: "/usr/bin/grok",
        home=tmp_path / "elsewhere",
    ) == "/usr/bin/grok"
    # An absent host is not detected and nothing is created for it.
    empty = tmp_path / "empty"
    empty.mkdir()
    assert "grok" not in hosts.detect_supported_hosts(
        home=empty, system="Darwin", which=lambda _name: None, applications=()
    )
    assert list(empty.iterdir()) == []


def test_detected_cli_hosts_register_grok_found_in_the_home_folder(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "grok_detected_module")
    fake, state = _fake_grok(tmp_path)
    home = tmp_path / "home"
    (home / ".grok" / "bin").mkdir(parents=True)
    shutil.copy(fake, home / ".grok" / "bin" / "grok")

    results = module.configure_detected_cli_hosts(
        tmp_path,
        sys.executable,
        home=home,
        which=lambda _name: None,
        selected={"grok"},
        applications=(),
    )

    assert results == {"grok": "configured"}
    assert [s["name"] for s in json.loads(state.read_text())] == ["elefante"]


def test_codex_keeps_its_installer_id_but_is_labelled_as_the_chatgpt_app():
    hosts = _load_module(ROOT / "scripts/setup/host_selection.py", "codex_label_module")

    assert "codex" in hosts.SUPPORTED_HOSTS
    assert hosts.HOST_LABELS["codex"] == "ChatGPT app (Codex)"
    assert hosts.HOST_LABELS["grok"] == "Grok CLI"



def test_bundled_host_cli_wins_over_a_stale_one_on_path(tmp_path):
    hosts = _load_module(ROOT / "scripts/setup/host_selection.py", "bundled_cli_module")
    apps = tmp_path / "Applications"
    bundled = apps / "ChatGPT.app" / "Contents" / "Resources" / "codex-cli" / "bin" / "codex"
    bundled.parent.mkdir(parents=True)
    bundled.write_text("#!/bin/sh\n", encoding="utf-8")
    bundled.chmod(0o755)

    chosen = hosts.host_executable(
        "codex", "codex", applications=(apps,), which=lambda _name: "/usr/local/bin/codex-old"
    )
    assert chosen == str(bundled)
    # Without the app, PATH is the only source.
    assert hosts.host_executable(
        "codex", "codex", applications=(tmp_path / "empty",), which=lambda _name: "/usr/local/bin/codex-old"
    ) == "/usr/local/bin/codex-old"
    # A host with no bundled CLI always uses PATH.
    assert hosts.host_executable(
        "openclaw", "openclaw", applications=(apps,), which=lambda _name: "/opt/openclaw"
    ) == "/opt/openclaw"


def test_detection_finds_hermes_cline_and_both_antigravity_apps(tmp_path):
    hosts = _load_module(ROOT / "scripts/setup/host_selection.py", "detect_new_hosts_module")
    home = tmp_path / "home"
    (home / ".cline").mkdir(parents=True)
    apps = tmp_path / "Applications"
    hermes = apps / "Hermes Agent.app" / "Contents" / "Resources" / "agent-payload" / "bin" / "hermes"
    hermes.parent.mkdir(parents=True)
    hermes.write_text("#!/bin/sh\n", encoding="utf-8")
    hermes.chmod(0o755)
    (apps / "Antigravity IDE.app").mkdir()

    detected = hosts.detect_supported_hosts(
        home=home, system="Darwin", which=lambda _name: None, applications=(apps,)
    )

    assert detected == {"cline", "hermes", "antigravity"}
    assert hosts.CERTIFIED_CUSTOMER_HOSTS == frozenset()


def test_json_host_adapter_never_replaces_a_user_owned_elefante_entry(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "json_host_ownership_module")
    config = tmp_path / "mcp.json"
    home = tmp_path / "home"
    original = {"mcpServers": {"other": {"command": "other"}, "elefante": {"command": "user"}}}
    config.write_text(__import__("json").dumps(original), encoding="utf-8")

    assert not module.configure_json_mcp(config, tmp_path, "/tmp/python", "cursor", manifest_home=home)
    assert __import__("json").loads(config.read_text(encoding="utf-8")) == original
    assert not (home / ".elefante" / "install-manifest.json").exists()


def test_customer_json_host_adapter_adopts_a_legacy_elefante_runtime(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "json_host_legacy_module")
    config = tmp_path / "mcp.json"
    home = tmp_path / "home"
    config.write_text(
        '{"mcpServers":{"elefante":{"command":"/old/python","args":["-m","src.mcp.server"]}}}',
        encoding="utf-8",
    )

    assert module.configure_json_mcp(
        config,
        tmp_path / "stable",
        "/stable/python",
        "cursor",
        manifest_home=home,
        adopt_legacy=True,
    )
    entry = __import__("json").loads(config.read_text(encoding="utf-8"))["mcpServers"]["elefante"]
    assert entry["command"] == "/stable/python"
    assert entry["args"] == ["-m", "src.mcp.stdio_bridge"]


def test_json_host_adapter_refreshes_only_its_unchanged_entry(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "json_host_refresh_module")
    config = tmp_path / "mcp.json"
    home = tmp_path / "home"
    config.write_text('{"mcpServers":{"other":{"command":"other"}}}', encoding="utf-8")

    assert module.configure_json_mcp(config, tmp_path, "/tmp/python-one", "cursor", manifest_home=home)
    assert module.configure_json_mcp(config, tmp_path, "/tmp/python-two", "cursor", manifest_home=home)
    servers = __import__("json").loads(config.read_text(encoding="utf-8"))["mcpServers"]
    assert servers["other"] == {"command": "other"}
    assert servers["elefante"]["command"] == "/tmp/python-two"

    servers["other"]["command"] = "user-edited"
    config.write_text(__import__("json").dumps({"mcpServers": servers}), encoding="utf-8")
    before = config.read_text(encoding="utf-8")
    assert not module.configure_json_mcp(config, tmp_path, "/tmp/python-three", "cursor", manifest_home=home)
    assert config.read_text(encoding="utf-8") == before


def test_gemini_adapter_does_not_treat_an_antigravity_directory_as_gemini_cli(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cursor_kiro.py", "gemini_detection_module")
    home = tmp_path / "home"
    (home / ".gemini" / "antigravity").mkdir(parents=True)

    result = module.configure_detected_hosts(
        tmp_path, "/tmp/python", home=home, selected={"gemini"}, which=lambda _: None
    )

    assert result == {}
    assert not (home / ".gemini" / "settings.json").exists()


def test_cli_agent_registration_and_uninstall_require_matching_host_configuration(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "cli_agents_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "cli_agents_manifest_module")
    configured = False
    calls = []

    def runner(command, **_):
        nonlocal configured
        calls.append(command)
        if command[2:4] == ["get", "elefante"]:
            return __import__("subprocess").CompletedProcess(
                command, 0 if configured else 1, stdout="registered-elefante\n" if configured else ""
            )
        if command[2] == "add":
            configured = True
            return __import__("subprocess").CompletedProcess(command, 0, stdout="")
        if command[2:4] == ["remove", "elefante"]:
            configured = False
            return __import__("subprocess").CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    result = module.configure_cli_host(
        "codex", "codex", tmp_path, "/tmp/python", home=tmp_path / "home", runner=runner
    )

    assert result == "configured"
    add = next(command for command in calls if command[2] == "add")
    assert "ELEFANTE_CLIENT_TOOL=codex" in add
    assert add[-3:] == ["/tmp/python", "-m", "src.mcp.stdio_bridge"]
    removed, preserved = manifest.remove_unchanged_host_commands(
        home=tmp_path / "home", apply=True, runner=runner
    )
    assert removed == ["codex:elefante"]
    assert preserved == []
    assert configured is False


def test_codex_recall_guidance_preserves_user_content_and_uninstalls_exact_block(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "codex_guidance_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "codex_guidance_manifest_module")
    home = tmp_path / "home"
    codex_home = home / ".codex"
    codex_home.mkdir(parents=True)
    agents = codex_home / "AGENTS.md"
    original = "# User guidance\n\n- Preserve this rule.\n"
    agents.write_text(original, encoding="utf-8")

    assert module.configure_codex_guidance(
        codex_home=codex_home, manifest_home=home
    ) == "configured"
    configured = agents.read_text(encoding="utf-8")
    assert configured.startswith(original)
    assert configured.count(module.CODEX_GUIDANCE_START) == 1
    assert "call `elefante-Recall`" in configured
    assert "at most once" in configured
    assert "self-contained question" in configured
    assert "do not retry" in configured
    assert "explicitly asks Elefante to remember" in configured
    assert 'invocation_mode="user_directed"' in configured
    assert "never put descriptive prose in `scope`" in configured
    assert "stored receipt is not proof" in configured
    assert "Never infer a memory request from ordinary conversation" in configured

    removed, preserved = manifest.remove_unchanged_files(home=home, apply=True)
    assert removed == [agents]
    assert preserved == []
    assert agents.read_text(encoding="utf-8") == original


def test_codex_recall_guidance_uses_active_override_and_preserves_modified_block(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "codex_override_guidance_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "codex_override_guidance_manifest_module")
    home = tmp_path / "home"
    codex_home = home / ".codex"
    codex_home.mkdir(parents=True)
    agents = codex_home / "AGENTS.md"
    override = codex_home / "AGENTS.override.md"
    agents.write_text("# Base guidance\n", encoding="utf-8")
    override.write_text("# Active override\n", encoding="utf-8")

    assert module.configure_codex_guidance(
        codex_home=codex_home, manifest_home=home
    ) == "configured"
    assert module.CODEX_GUIDANCE_START not in agents.read_text(encoding="utf-8")
    modified = override.read_text(encoding="utf-8").replace(
        "call `elefante-Recall`", "ask before calling `elefante-Recall`"
    )
    override.write_text(modified, encoding="utf-8")

    assert module.configure_codex_guidance(
        codex_home=codex_home, manifest_home=home
    ) == "preserved"
    removed, preserved = manifest.remove_unchanged_files(home=home, apply=True)
    assert removed == []
    assert preserved == [override]
    assert override.read_text(encoding="utf-8") == modified


def test_codex_memory_guidance_upgrades_an_unchanged_recall_only_block(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "codex_guidance_upgrade_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "codex_guidance_upgrade_manifest_module")
    home = tmp_path / "home"
    codex_home = home / ".codex"
    codex_home.mkdir(parents=True)
    agents = codex_home / "AGENTS.md"
    legacy_block = f"""{module.CODEX_GUIDANCE_START}
## Elefante memory

- Before answering a question that may depend on stored preferences, prior decisions, or project context, call `elefante-Recall` with the complete question.
- If Recall reports `no_match`, `blocked`, or `unavailable`, do not invent prior context; continue from current evidence or say that the prior context is unavailable.
{module.CODEX_GUIDANCE_END}"""
    agents.write_text(legacy_block + "\n", encoding="utf-8")
    manifest.record_emitted_text_block(
        agents,
        module.CODEX_GUIDANCE_SURFACE,
        module.CODEX_GUIDANCE_START,
        module.CODEX_GUIDANCE_END,
        created=True,
        leading_separator="",
        trailing_separator="\n",
        home=home,
    )

    assert module.configure_codex_guidance(
        codex_home=codex_home, manifest_home=home
    ) == "updated"
    upgraded = agents.read_text(encoding="utf-8")
    assert upgraded.count(module.CODEX_GUIDANCE_START) == 1
    assert "explicitly asks Elefante to remember" in upgraded
    assert 'invocation_mode="user_directed"' in upgraded
    assert "never put descriptive prose in `scope`" in upgraded
    assert "stored receipt is not proof" in upgraded
    assert manifest.remove_unchanged_files(home=home, apply=False)[0] == [agents]


def test_codex_surface_requires_registration_and_recall_routing(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "codex_ready_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "codex_ready_manifest_module")
    home = tmp_path / "home"
    configuration = '{"name":"elefante"}'
    manifest.record_host_command(
        "codex:elefante",
        "codex",
        ["codex", "mcp", "get", "elefante"],
        ["codex", "mcp", "add", "elefante"],
        ["codex", "mcp", "remove", "elefante"],
        configuration,
        home=home,
    )

    def runner(command, **_kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=configuration)

    assert manifest.configured_surfaces(home, runner=runner) == set()
    assert module.configure_codex_guidance(
        codex_home=home / ".codex", manifest_home=home
    ) == "configured"
    assert manifest.configured_surfaces(home, runner=runner) == {"codex"}


def test_codex_surface_follows_a_later_active_override_without_rewriting_it(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "codex_precedence_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "codex_precedence_manifest_module")
    home = tmp_path / "home"
    codex_home = home / ".codex"
    configuration = '{"name":"elefante"}'
    manifest.record_host_command(
        "codex:elefante",
        "codex",
        ["codex", "mcp", "get", "elefante"],
        ["codex", "mcp", "add", "elefante"],
        ["codex", "mcp", "remove", "elefante"],
        configuration,
        home=home,
    )

    def runner(command, **_kwargs):
        return subprocess.CompletedProcess(command, 0, stdout=configuration)

    assert module.configure_codex_guidance(
        codex_home=codex_home,
        manifest_home=home,
    ) == "configured"
    assert manifest.configured_surfaces(home, runner=runner) == {"codex"}

    override = codex_home / "AGENTS.override.md"
    user_override = "# User override\n\n- Preserve this active rule.\n"
    override.write_text(user_override, encoding="utf-8")
    assert manifest.configured_surfaces(home, runner=runner) == set()
    assert override.read_text(encoding="utf-8") == user_override

    assert module.configure_codex_guidance(
        codex_home=codex_home,
        manifest_home=home,
    ) == "configured"
    assert override.read_text(encoding="utf-8").startswith(user_override)
    assert manifest.configured_surfaces(home, runner=runner) == {"codex"}


def test_openclaw_adapter_uses_native_registry_and_safe_manifest_ownership(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "openclaw_cli_agents_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "openclaw_manifest_module")
    configured = False
    calls = []

    def runner(command, **_):
        nonlocal configured
        calls.append(command)
        if command[2:4] == ["show", "elefante"]:
            return __import__("subprocess").CompletedProcess(
                command, 0 if configured else 1, stdout='{"name":"elefante"}' if configured else ""
            )
        if command[2] == "add":
            configured = True
            return __import__("subprocess").CompletedProcess(command, 0, stdout="")
        if command[2:4] == ["unset", "elefante"]:
            configured = False
            return __import__("subprocess").CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    home = tmp_path / "home"
    assert module.configure_cli_host("openclaw", "openclaw", tmp_path, "/tmp/python", home=home, runner=runner) == "configured"
    add = next(command for command in calls if command[2] == "add")
    assert add[:5] == ["openclaw", "mcp", "add", "elefante", "--command"]
    assert "ELEFANTE_CLIENT_TOOL=openclaw" in add
    removed, preserved = manifest.remove_unchanged_host_commands(home=home, apply=True, runner=runner)
    assert removed == ["openclaw:elefante"]
    assert preserved == []
    assert configured is False


def test_host_configuration_hash_canonicalizes_json_but_not_plain_text():
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "host_configuration_hash_module")
    first = '{"transport":{"env":{"B":"2","A":"1"}},"name":"elefante"}'
    reordered = '{"name":"elefante","transport":{"env":{"A":"1","B":"2"}}}'
    assert manifest.configuration_hash(first) == manifest.configuration_hash(reordered)
    assert manifest.configuration_hash("plain\n") != manifest.configuration_hash("plain")


def test_host_configuration_match_treats_a_malformed_command_manifest_as_unowned(tmp_path):
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "malformed_host_manifest_module")
    target = manifest.manifest_path(tmp_path)
    target.parent.mkdir(parents=True)
    target.write_text('{"files": {}, "commands": []}', encoding="utf-8")

    assert manifest.matching_host_add_command("codex:elefante", "configuration", tmp_path) is None


def test_cli_agent_does_not_replace_an_existing_user_registration(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "cli_agents_existing_module")
    calls = []

    def runner(command, **_):
        calls.append(command)
        return __import__("subprocess").CompletedProcess(command, 0, stdout="user-managed\n")

    result = module.configure_cli_host(
        "claude-code", "claude", tmp_path, "/tmp/python", home=tmp_path / "home", runner=runner
    )

    assert result == "already-present"
    assert calls == [["claude", "mcp", "get", "elefante"]]


def test_customer_codex_adapter_adopts_a_legacy_elefante_runtime(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "cli_agents_legacy_module")
    state = {
        "name": "elefante",
        "transport": {
            "command": "/old/python",
            "args": ["-m", "src.mcp.server"],
            "env": {"PYTHONPATH": "/old/elefante"},
        },
    }
    calls = []

    def runner(command, **_):
        nonlocal state
        calls.append(command)
        if command[2:4] == ["get", "elefante"]:
            return subprocess.CompletedProcess(command, 0 if state else 1, stdout=json.dumps(state) if state else "")
        if command[2:4] == ["remove", "elefante"]:
            state = {}
            return subprocess.CompletedProcess(command, 0, stdout="")
        if command[2] == "add":
            state = {
                "name": "elefante",
                "transport": {
                    "command": command[-3],
                    "args": command[-2:],
                    "env": module.bridge_environment(tmp_path / "stable", "codex"),
                },
            }
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    result = module.configure_cli_host(
        "codex",
        "codex",
        tmp_path / "stable",
        "/stable/python",
        home=tmp_path / "home",
        runner=runner,
        adopt_legacy=True,
    )

    assert result == "updated"
    assert state["transport"]["command"] == "/stable/python"
    assert any(command[2:4] == ["remove", "elefante"] for command in calls)


def test_cli_agent_refreshes_only_an_unchanged_installer_owned_registration(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "cli_agents_upgrade_module")
    state = "missing"
    calls = []

    def runner(command, **_):
        nonlocal state
        calls.append(command)
        if command[2:4] == ["get", "elefante"]:
            return subprocess.CompletedProcess(command, 0 if state != "missing" else 1, stdout=f"{state}\n")
        if command[2:4] == ["remove", "elefante"]:
            state = "missing"
            return subprocess.CompletedProcess(command, 0, stdout="")
        if command[2] == "add":
            state = "new" if any("/new-location" in part for part in command) else "old"
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    home = tmp_path / "home"
    assert module.configure_cli_host(
        "codex", "codex", tmp_path / "old-location", "/tmp/python", home=home, runner=runner
    ) == "configured"
    assert module.configure_cli_host(
        "codex", "codex", tmp_path / "new-location", "/tmp/python", home=home, runner=runner
    ) == "updated"
    assert state == "new"
    assert any(command[2:4] == ["remove", "elefante"] for command in calls)


def test_cli_agent_restores_owned_registration_when_refresh_fails(tmp_path):
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "cli_agents_rollback_module")
    state = "missing"

    def runner(command, **_):
        nonlocal state
        if command[2:4] == ["get", "elefante"]:
            return subprocess.CompletedProcess(command, 0 if state != "missing" else 1, stdout=f"{state}\n")
        if command[2:4] == ["remove", "elefante"]:
            state = "missing"
            return subprocess.CompletedProcess(command, 0, stdout="")
        if command[2] == "add":
            if any("/new-location" in part for part in command):
                return subprocess.CompletedProcess(command, 1, stdout="")
            state = "old"
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    home = tmp_path / "home"
    assert module.configure_cli_host(
        "codex", "codex", tmp_path / "old-location", "/tmp/python", home=home, runner=runner
    ) == "configured"
    assert module.configure_cli_host(
        "codex", "codex", tmp_path / "new-location", "/tmp/python", home=home, runner=runner
    ) == "failed"
    assert state == "old"


def test_codex_registration_rolls_back_when_recall_guidance_fails(tmp_path, monkeypatch):
    module = _load_module(
        ROOT / "scripts/setup/configure_cli_agents.py",
        "codex_guidance_transaction_module",
    )
    state = "missing"

    def runner(command, **_):
        nonlocal state
        if command[2:4] == ["get", "elefante"]:
            return subprocess.CompletedProcess(
                command,
                0 if state != "missing" else 1,
                stdout=f"{state}\n" if state != "missing" else "",
            )
        if command[2:4] == ["remove", "elefante"]:
            state = "missing"
            return subprocess.CompletedProcess(command, 0, stdout="")
        if command[2] == "add":
            state = "configured"
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    monkeypatch.setattr(module, "configure_codex_guidance", lambda **_: "failed")
    home = tmp_path / "home"

    assert module.configure_cli_host(
        "codex", "codex", tmp_path, "/tmp/python", home=home, runner=runner
    ) == "failed"
    assert state == "missing"
    manifest = home / ".elefante" / "install-manifest.json"
    assert not manifest.exists() or not json.loads(manifest.read_text(encoding="utf-8"))["commands"]


def test_codex_refresh_restores_owned_registration_when_recall_guidance_fails(
    tmp_path, monkeypatch
):
    module = _load_module(
        ROOT / "scripts/setup/configure_cli_agents.py",
        "codex_guidance_refresh_transaction_module",
    )
    state = "missing"

    def runner(command, **_):
        nonlocal state
        if command[2:4] == ["get", "elefante"]:
            return subprocess.CompletedProcess(
                command,
                0 if state != "missing" else 1,
                stdout=f"{state}\n" if state != "missing" else "",
            )
        if command[2:4] == ["remove", "elefante"]:
            state = "missing"
            return subprocess.CompletedProcess(command, 0, stdout="")
        if command[2] == "add":
            state = "new" if any("/new-location" in part for part in command) else "old"
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    home = tmp_path / "home"
    assert module.configure_cli_host(
        "codex", "codex", tmp_path / "old-location", "/tmp/python", home=home, runner=runner
    ) == "configured"
    old_manifest = (home / ".elefante" / "install-manifest.json").read_text(
        encoding="utf-8"
    )
    monkeypatch.setattr(module, "configure_codex_guidance", lambda **_: "failed")

    assert module.configure_cli_host(
        "codex", "codex", tmp_path / "new-location", "/tmp/python", home=home, runner=runner
    ) == "failed"
    assert state == "old"
    assert (home / ".elefante" / "install-manifest.json").read_text(
        encoding="utf-8"
    ) == old_manifest


def test_codex_guidance_failure_reports_partial_when_registration_rollback_fails(
    tmp_path, monkeypatch
):
    module = _load_module(
        ROOT / "scripts/setup/configure_cli_agents.py",
        "codex_guidance_partial_transaction_module",
    )
    state = "missing"

    def runner(command, **_):
        nonlocal state
        if command[2:4] == ["get", "elefante"]:
            return subprocess.CompletedProcess(
                command,
                0 if state != "missing" else 1,
                stdout=f"{state}\n" if state != "missing" else "",
            )
        if command[2:4] == ["remove", "elefante"]:
            return subprocess.CompletedProcess(command, 1, stdout="")
        if command[2] == "add":
            state = "configured"
            return subprocess.CompletedProcess(command, 0, stdout="")
        raise AssertionError(command)

    monkeypatch.setattr(module, "configure_codex_guidance", lambda **_: "failed")

    assert module.configure_cli_host(
        "codex", "codex", tmp_path, "/tmp/python", home=tmp_path / "home", runner=runner
    ) == "partial"
    assert state == "configured"


@pytest.mark.integration
def test_codex_cli_registration_round_trip_uses_an_isolated_config_home():
    codex = shutil.which("codex")
    if not codex:
        pytest.skip("Codex CLI is not installed")
    module = _load_module(ROOT / "scripts/setup/configure_cli_agents.py", "codex_cli_roundtrip_module")
    manifest = _load_module(ROOT / "scripts/setup/install_manifest.py", "codex_cli_roundtrip_manifest_module")
    with tempfile.TemporaryDirectory(prefix="elefante-codex-") as temp_dir:
        temp_root = Path(temp_dir)
        codex_home = temp_root / "codex"
        codex_home.mkdir()
        environment = {**os.environ, "CODEX_HOME": str(codex_home)}

        def runner(command, **kwargs):
            return subprocess.run(command, env=environment, **kwargs)

        result = module.configure_cli_host(
            "codex",
            codex,
            ROOT,
            sys.executable,
            home=temp_root / "elefante-home",
            runner=runner,
            codex_home=codex_home,
        )
        assert result == "configured"
        current = runner([codex, "mcp", "get", "elefante", "--json"], capture_output=True, text=True, check=False)
        assert current.returncode == 0
        registration = json.loads(current.stdout)
        assert registration["transport"] == {
            "type": "stdio",
            "command": sys.executable,
            "args": ["-m", "src.mcp.stdio_bridge"],
            "env": module.bridge_environment(ROOT, "codex"),
            "env_vars": [],
            "cwd": None,
        }

        relocated = temp_root / "relocated-elefante"
        assert module.configure_cli_host(
            "codex",
            codex,
            relocated,
            sys.executable,
            home=temp_root / "elefante-home",
            runner=runner,
            codex_home=codex_home,
        ) == "updated"
        refreshed = runner([codex, "mcp", "get", "elefante", "--json"], capture_output=True, text=True, check=False)
        assert refreshed.returncode == 0
        assert json.loads(refreshed.stdout)["transport"]["env"] == module.bridge_environment(relocated, "codex")

        # A later user-owned replacement must never be removed by Elefante's
        # manifest-driven uninstall, even though it has the same server name.
        assert runner([codex, "mcp", "remove", "elefante"], capture_output=True, text=True, check=False).returncode == 0
        user_add = [
            codex,
            "mcp",
            "add",
            "elefante",
            "--",
            sys.executable,
            "-m",
            "src.mcp.stdio_bridge",
        ]
        assert runner(user_add, capture_output=True, text=True, check=False).returncode == 0

        removed, preserved = manifest.remove_unchanged_host_commands(
            home=temp_root / "elefante-home", apply=True, runner=runner
        )
        assert removed == []
        assert preserved == ["codex:elefante"]
        assert runner([codex, "mcp", "get", "elefante"], capture_output=True, text=True, check=False).returncode == 0

        # Restore the installer-owned registration, then prove normal removal.
        assert runner([codex, "mcp", "remove", "elefante"], capture_output=True, text=True, check=False).returncode == 0
        assert module.configure_cli_host(
            "codex",
            codex,
            relocated,
            sys.executable,
            home=temp_root / "elefante-home",
            runner=runner,
            codex_home=codex_home,
        ) == "configured"

        removed, preserved = manifest.remove_unchanged_host_commands(
            home=temp_root / "elefante-home", apply=True, runner=runner
        )
        assert removed == ["codex:elefante"]
        assert preserved == []
        assert runner([codex, "mcp", "get", "elefante"], capture_output=True, text=True, check=False).returncode != 0


def test_install_daemon_service_uses_explicit_apply_and_requires_health(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_daemon_service_module")
    calls = []
    monkeypatch.setattr(module, "run_command", lambda command, **_: calls.append(command) or True)

    assert module.install_daemon_service(tmp_path, "/tmp/python", health_waiter=lambda: True) is True
    assert calls == [["/tmp/python", str(tmp_path / "scripts/lifecycle/daemon_service.py"), "install", "--apply"]]


def test_install_daemon_service_fails_closed_when_service_never_becomes_healthy(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/setup/install.py", "install_daemon_service_health_failure_module")
    module.logger = module.Logger(spinner_enabled=False)
    monkeypatch.setattr(module, "run_command", lambda *_args, **_kwargs: True)

    assert module.install_daemon_service(tmp_path, "/tmp/python", health_waiter=lambda: False) is False


def test_daemon_health_check_requires_the_expected_loopback_payload():
    module = _load_module(ROOT / "scripts/setup/install.py", "daemon_health_check_module")

    class Response:
        def __init__(self, payload):
            self.payload = payload

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def read(self):
            return __import__("json").dumps(self.payload).encode("utf-8")

    expected = {
        "status": "ok",
        "service": "elefante-daemon",
        "transport": "streamable-http",
    }
    assert module.daemon_health_check(lambda *_args, **_kwargs: Response(expected)) is True
    assert module.daemon_health_check(lambda *_args, **_kwargs: Response({"status": "ok"})) is False


def test_wait_for_daemon_health_is_bounded_and_retries_until_ready():
    module = _load_module(ROOT / "scripts/setup/install.py", "wait_for_daemon_health_module")
    attempts = []

    def health_check():
        attempts.append(None)
        return len(attempts) == 3

    assert module.wait_for_daemon_health(
        health_check=health_check, clock=lambda: 0, sleeper=lambda _: None
    ) is True
    assert len(attempts) == 3

    ticks = iter((0, 0, 1))
    assert module.wait_for_daemon_health(
        timeout_seconds=0.5,
        health_check=lambda: False,
        clock=lambda: next(ticks),
        sleeper=lambda _: None,
    ) is False


def test_install_manifest_records_only_emitted_files(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "install_manifest_module")
    emitted = tmp_path / "user-config" / "mcp.json"
    emitted.parent.mkdir()
    emitted.write_text("{}", encoding="utf-8")

    manifest = module.record_emitted_file(emitted, "vscode-copilot", home=tmp_path / "home")
    payload = __import__("json").loads(manifest.read_text(encoding="utf-8"))
    assert payload["files"][str(emitted.resolve())]["surface"] == "vscode-copilot"
    assert payload["files"][str(emitted.resolve())]["sha256"] == module.file_hash(emitted)

    removed, preserved = module.remove_unchanged_files(home=tmp_path / "home", apply=True)
    assert removed == [emitted]
    assert preserved == []

    emitted.write_text("user edit", encoding="utf-8")
    module.record_emitted_file(emitted, "vscode-copilot", home=tmp_path / "home")
    emitted.write_text("user edit after install", encoding="utf-8")
    removed, preserved = module.remove_unchanged_files(home=tmp_path / "home", apply=True)
    assert removed == []
    assert preserved == [emitted]


def test_install_manifest_records_customer_runtime_without_losing_owned_surfaces(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "runtime_manifest_module")
    home = tmp_path / "home"
    emitted = tmp_path / "mcp.json"
    emitted.write_text("{}", encoding="utf-8")
    module.record_emitted_file(emitted, "vscode-copilot", home=home)

    target = module.record_runtime_installation(
        app_root=tmp_path / "app" / "current",
        data_root=home / ".elefante" / "data",
        version="9.9.9",
        scope="customer",
        source_commit=TEST_SOURCE_COMMIT,
        release_channel="release",
        source_clean=True,
        home=home,
    )
    payload = json.loads(target.read_text(encoding="utf-8"))

    assert payload["schema_version"] == 3
    assert payload["runtime"]["scope"] == "customer"
    assert payload["runtime"]["source_commit"] == TEST_SOURCE_COMMIT
    assert payload["runtime"]["release_channel"] == "release"
    assert module.read_runtime_installation(home)["version"] == "9.9.9"
    assert module.configured_surfaces(home) == {"vscode-copilot"}


def test_runtime_identity_tracks_upgrade_repair_and_known_good_rollback(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "runtime_upgrade_module")
    home = tmp_path / "home"
    app_root = tmp_path / "app" / "current"
    data_root = home / ".elefante" / "data"

    module.record_runtime_installation(
        app_root=app_root,
        data_root=data_root,
        version="2.12.2",
        scope="customer",
        source_commit="a" * 40,
        release_channel="release",
        source_clean=True,
        home=home,
    )
    module.record_runtime_installation(
        app_root=app_root,
        data_root=data_root,
        version="2.12.3",
        scope="customer",
        source_commit="b" * 40,
        release_channel="candidate",
        source_clean=True,
        home=home,
    )
    upgraded = module.read_runtime_installation(home)
    assert upgraded["version"] == "2.12.3"
    assert upgraded["source_commit"] == "b" * 40

    module.record_runtime_installation(
        app_root=app_root,
        data_root=data_root,
        version="2.12.3",
        scope="customer",
        source_commit="b" * 40,
        release_channel="candidate",
        source_clean=True,
        home=home,
    )
    assert module.read_runtime_installation(home) == upgraded

    module.record_runtime_installation(
        app_root=app_root,
        data_root=data_root,
        version="2.12.2",
        scope="customer",
        source_commit="a" * 40,
        release_channel="release",
        source_clean=True,
        home=home,
    )
    rolled_back = module.read_runtime_installation(home)
    assert rolled_back["version"] == "2.12.2"
    assert rolled_back["source_commit"] == "a" * 40
    assert rolled_back["release_channel"] == "release"


def test_json_surface_verification_ignores_unrelated_user_settings(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "surface_verification_module")
    home = tmp_path / "home"
    config = tmp_path / "mcp.json"
    config.write_text('{"servers":{"elefante":{"command":"bridge"}}}', encoding="utf-8")
    module.record_emitted_json_entry(
        config,
        "vscode-copilot",
        ("servers", "elefante"),
        created=True,
        home=home,
    )

    config.write_text(
        '{"servers":{"elefante":{"command":"bridge"},"other":{"command":"other"}}}',
        encoding="utf-8",
    )

    assert module.configured_surfaces(home) == {"vscode-copilot"}
    removed, preserved = module.remove_unchanged_files(home=home, apply=True)
    assert removed == []
    assert preserved == [config]


def test_host_detection_and_customer_runtime_conflict_are_explicit(tmp_path):
    hosts = _load_module(ROOT / "scripts/setup/host_selection.py", "host_detection_module")
    install = _load_module(ROOT / "scripts/setup/install.py", "install_scope_module")
    home = tmp_path / "home"
    (home / ".cursor").mkdir(parents=True)
    (home / ".gemini" / "config").mkdir(parents=True)
    (home / "Library" / "Application Support" / "Code" / "User").mkdir(parents=True)
    binaries = {"codex": "/usr/local/bin/codex"}

    detected = hosts.detect_supported_hosts(
        home=home,
        system="Darwin",
        which=lambda command: binaries.get(command),
        applications=(),
    )

    assert detected == {"antigravity", "codex", "cursor", "vscode-copilot"}
    # A customer connects exactly the hosts they chose. Nothing is mandatory
    # and nothing is added behind their back.
    selected, required = install.installation_host_plan(
        installation_scope="customer",
        requested_hosts={"cline"},
        detected_hosts=detected | {"cline"},
    )
    assert selected == {"cline"}
    assert required == {"cline"}
    selected, required = install.installation_host_plan(
        installation_scope="customer",
        requested_hosts=None,
        detected_hosts=detected,
    )
    assert selected == set()
    assert required == set()
    assert install.uncovered_required_hosts({"cursor"}, detected) == []
    assert install.uncovered_required_hosts({"hermes"}, detected) == ["hermes"]
    selected, required = install.installation_host_plan(
        installation_scope="developer",
        requested_hosts={"codex"},
        detected_hosts=detected,
    )
    assert selected == {"codex"}
    assert required == {"codex"}
    assert install.developer_runtime_conflicts_with_customer(
        installation_scope="developer",
        root_dir=tmp_path / "developer-checkout",
        existing_runtime={
            "app_root": str(tmp_path / "app" / "current"),
            "data_root": str(home / ".elefante" / "data"),
            "scope": "customer",
            "version": "9.9.9",
        },
    )


def test_clean_customer_project_setup_is_strict_idempotent_and_rollback_safe(
    tmp_path,
):
    install = _load_module(
        ROOT / "scripts/setup/install.py",
        "install_project_setup_module",
    )
    data_dir = tmp_path / "data"
    project_root = tmp_path / "company" / "alpha"
    project_root.mkdir(parents=True)

    with pytest.raises(ValueError, match="at least one project"):
        install.plan_project_setup(
            data_dir=data_dir,
            installation_scope="customer",
            existing_runtime=None,
            project_values=None,
            requested_mode="auto",
        )

    plan = install.plan_project_setup(
        data_dir=data_dir,
        installation_scope="customer",
        existing_runtime=None,
        project_values=[f"Alpha={project_root}"],
        requested_mode="auto",
    )
    registry_path = Path(plan["registry_path"])
    strict_marker_path = Path(plan["strict_marker_path"])
    snapshot_path = data_dir / "dashboard_snapshot.json"
    rollback = install.ProjectSetupRollback(
        [registry_path, strict_marker_path, snapshot_path]
    )

    first = install.apply_project_setup(plan)
    second = install.apply_project_setup(plan)
    snapshot_path.write_text('{"generated":"during-install"}', encoding="utf-8")

    assert first["mode"] == "strict"
    assert len(first["projects"]) == 1
    assert second["projects"] == first["projects"]
    assert install.verify_project_setup(plan) is True
    assert install.installation_acceptance_workspace(plan) == str(
        project_root.resolve()
    )

    rollback.rollback()
    assert not registry_path.exists()
    assert not strict_marker_path.exists()
    assert not snapshot_path.exists()


def test_first_run_receipt_is_private_content_free_and_exact(tmp_path):
    install = _load_module(
        ROOT / "scripts/setup/install.py",
        "install_first_run_receipt_module",
    )
    receipt_path = tmp_path / install.FIRST_RUN_RECEIPT_FILE_NAME
    receipt = {
        "schema_version": 1,
        "operation": "first_run_acceptance",
        "status": "VERIFIED_COMPLETE",
        "finished_at": "2026-08-30T14:00:00+00:00",
        "checks": [
            {
                "name": name,
                "passed": True,
                "code": f"{name.upper()}_VERIFIED",
            }
            for name in (
                "project_isolation",
                "disposable_recall",
                "acceptance_cleanup",
                "initial_backup",
            )
        ],
        "acceptance_operation_id": "11111111-1111-4111-8111-111111111111",
        "backup_operation_id": "22222222-2222-4222-8222-222222222222",
        "initial_backup": {
            "archive_name": "elefante_data_backup_20260830.zip",
            "archive_sha256": "a" * 64,
        },
        "memory_content_included": False,
        "project_path_included": False,
        "next_action": "open_elefante_home",
    }
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    os.chmod(receipt_path, 0o600)

    assert install.verify_first_run_receipt(tmp_path) is True

    receipt["workspace"] = "/private/tmp/customer-project"
    receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
    os.chmod(receipt_path, 0o600)
    assert install.verify_first_run_receipt(tmp_path) is False


def test_first_run_runner_passes_workspace_only_in_private_environment(
    tmp_path,
    monkeypatch,
):
    install = _load_module(
        ROOT / "scripts/setup/install.py",
        "install_first_run_runner_module",
    )
    calls = []

    def run_command(command, **kwargs):
        calls.append((command, kwargs))
        return True

    monkeypatch.setattr(install, "run_command", run_command)
    workspace = tmp_path / "customer-project"
    workspace.mkdir()
    data_dir = tmp_path / "data"

    assert install.run_first_run_acceptance(
        tmp_path,
        "/usr/bin/python3",
        data_dir=data_dir,
        workspace=str(workspace),
    ) is True
    command, kwargs = calls[0]
    assert command == [
        "/usr/bin/python3",
        str(tmp_path / "scripts/verify/verify_mcp_handshake.py"),
        "--installation-acceptance",
    ]
    assert str(workspace) not in command
    assert kwargs["env"]["ELEFANTE_ACCEPTANCE_WORKSPACE"] == str(workspace)
    assert kwargs["env"]["ELEFANTE_DATA_DIR"] == str(data_dir.resolve())


def test_upgrade_project_setup_preserves_compatibility_for_home_review(tmp_path):
    install = _load_module(
        ROOT / "scripts/setup/install.py",
        "install_project_upgrade_module",
    )
    data_dir = tmp_path / "data"
    project_root = tmp_path / "company" / "alpha"
    project_root.mkdir(parents=True)
    existing_runtime = {
        "app_root": str(tmp_path / "app"),
        "data_root": str(data_dir),
        "scope": "customer",
        "version": "2.13.0",
    }

    plan = install.plan_project_setup(
        data_dir=data_dir,
        installation_scope="customer",
        existing_runtime=existing_runtime,
        project_values=None,
        requested_mode="auto",
    )

    assert plan["configure"] is False
    assert plan["review_required"] is True
    assert not Path(plan["registry_path"]).exists()
    with pytest.raises(ValueError, match="reviewed in Elefante Home"):
        install.plan_project_setup(
            data_dir=data_dir,
            installation_scope="customer",
            existing_runtime=existing_runtime,
            project_values=[f"Alpha={project_root}"],
            requested_mode="auto",
        )


def test_project_setup_rollback_restores_exact_existing_bytes_and_mode(tmp_path):
    install = _load_module(
        ROOT / "scripts/setup/install.py",
        "install_project_rollback_module",
    )
    registry_path = tmp_path / "data" / "projects.json"
    snapshot_path = tmp_path / "data" / "dashboard_snapshot.json"
    registry_path.parent.mkdir(parents=True)
    registry_path.write_bytes(b'{"original":true}\n')
    snapshot_path.write_bytes(b'{"snapshot":"original"}\n')
    os.chmod(registry_path, 0o640)
    os.chmod(snapshot_path, 0o600)
    rollback = install.ProjectSetupRollback([registry_path, snapshot_path])

    registry_path.write_bytes(b'{"changed":true}')
    snapshot_path.unlink()
    rollback.rollback()

    assert registry_path.read_bytes() == b'{"original":true}\n'
    assert snapshot_path.read_bytes() == b'{"snapshot":"original"}\n'
    assert registry_path.stat().st_mode & 0o777 == 0o640
    assert snapshot_path.stat().st_mode & 0o777 == 0o600


def test_installer_snapshot_verification_requires_project_registry_contract(tmp_path):
    install = _load_module(
        ROOT / "scripts/setup/install.py",
        "install_dashboard_project_contract_module",
    )
    snapshot_path = tmp_path / "dashboard_snapshot.json"
    snapshot_path.write_text(
        json.dumps(
            {
                "generated_at": "2026-08-29T12:00:00+00:00",
                "stats": {},
                "nodes": [],
                "edges": [],
            }
        ),
        encoding="utf-8",
    )
    assert install.verify_dashboard_snapshot(tmp_path) is False

    payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    payload["project_registry"] = {
        "status": "ready",
        "schema_version": 1,
        "mode": "compatibility",
        "revision": 0,
        "projects": [],
    }
    snapshot_path.write_text(json.dumps(payload), encoding="utf-8")
    assert install.verify_dashboard_snapshot(tmp_path) is True


def test_uninstall_removes_only_owned_json_entry_from_shared_config(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "install_manifest_json_entry_module")
    config = tmp_path / "mcp.json"
    config.write_text(
        '{"servers":{"other":{"command":"other"},"elefante":{"command":"elefante"}}}',
        encoding="utf-8",
    )
    home = tmp_path / "home"
    module.record_emitted_json_entry(
        config, "vscode-copilot", ("servers", "elefante"), created=False, home=home
    )

    removed, preserved = module.remove_unchanged_files(home=home, apply=True)

    assert removed == [config]
    assert preserved == []
    assert __import__("json").loads(config.read_text(encoding="utf-8")) == {
        "servers": {"other": {"command": "other"}}
    }


def test_uninstall_deletes_empty_installer_created_json_config(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "install_manifest_created_json_module")
    config = tmp_path / "mcp.json"
    config.write_text('{"servers":{"elefante":{"command":"elefante"}}}', encoding="utf-8")
    home = tmp_path / "home"
    module.record_emitted_json_entry(
        config, "vscode-copilot", ("servers", "elefante"), created=True, home=home
    )

    removed, preserved = module.remove_unchanged_files(home=home, apply=True)

    assert removed == [config]
    assert preserved == []
    assert not config.exists()


def test_complete_uninstall_can_clear_customer_runtime_identity(tmp_path):
    module = _load_module(ROOT / "scripts/setup/install_manifest.py", "clear_runtime_module")
    home = tmp_path / "home"
    module.record_runtime_installation(
        app_root=tmp_path / "app" / "current",
        data_root=home / ".elefante" / "data",
        version="9.9.9",
        scope="customer",
        source_commit=TEST_SOURCE_COMMIT,
        release_channel="release",
        source_clean=True,
        home=home,
    )

    module.clear_runtime_installation(home)

    assert module.read_runtime_installation(home) is None
    assert not module.manifest_path(home).exists()


def test_daemon_uninstall_preserves_modified_service_without_stopping_it(monkeypatch, tmp_path):
    module = _load_module(ROOT / "scripts/lifecycle/daemon_service.py", "daemon_uninstall_safety_module")
    home = tmp_path / "home"
    path = module.service_path(home, "Linux")
    path.parent.mkdir(parents=True)
    path.write_text(module.render_service(home, "Linux"), encoding="utf-8")
    module.record_emitted_file(path, "daemon-service", home)
    path.write_text("user-managed service", encoding="utf-8")
    commands = []
    monkeypatch.setattr(module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(module, "_run", lambda command, apply: commands.append((command, apply)))

    module.uninstall(home, apply=True)

    assert commands == []
    assert path.read_text(encoding="utf-8") == "user-managed service"


def test_daemon_uninstall_removes_owned_launchd_unit_after_job_already_stopped(
    monkeypatch,
    tmp_path,
):
    module = _load_module(
        ROOT / "scripts/lifecycle/daemon_service.py",
        "daemon_uninstall_stopped_launchd_module",
    )
    home = tmp_path / "home"
    path = module.service_path(home, "Darwin")
    path.parent.mkdir(parents=True)
    path.write_text(module.render_service(home, "Darwin"), encoding="utf-8")
    module.record_emitted_file(path, "daemon-service", home)
    commands = []
    monkeypatch.setattr(module.platform, "system", lambda: "Darwin")
    monkeypatch.setattr(
        module,
        "_run_optional",
        lambda command, apply: commands.append((command, apply)),
    )

    module.uninstall(home, apply=True)

    assert commands == [
        (["launchctl", "bootout", f"gui/{module.os.getuid()}", str(path)], True)
    ]
    assert not path.exists()
    assert not module.is_unchanged_emitted_file(path, home)


@pytest.mark.asyncio
async def test_database_verification_uses_configured_storage_paths(monkeypatch, tmp_path):
    """BUG-039: fresh SQLite installs must not report a retired Chroma path."""
    module = _load_module(ROOT / "scripts/setup/init_databases.py", "init_databases_paths_module")
    data_dir = tmp_path / "data"
    vector_dir = data_dir / "vector"
    graph_dir = data_dir / "kuzu_db"

    config = SimpleNamespace(
        elefante=SimpleNamespace(
            data_dir=str(data_dir),
            vector_store=SimpleNamespace(type="sqlite", persist_directory=str(vector_dir)),
            graph_store=SimpleNamespace(database_path=str(graph_dir)),
        )
    )

    events = []
    monkeypatch.setattr(module, "get_config", lambda: config)
    monkeypatch.setattr(module.logger, "info", lambda event, **values: events.append((event, values)))

    assert await module.verify_setup() is True
    paths_event = next(values for event, values in events if event == "Data directories")
    assert paths_event["vector_dir"] == str(vector_dir)
    assert paths_event["graph_dir"] == str(graph_dir)
    assert "chroma" not in paths_event["vector_dir"].lower()


def test_database_initializer_does_not_create_customer_memories() -> None:
    source = (ROOT / "scripts/setup/init_databases.py").read_text(encoding="utf-8")

    assert "inject_seed_memory" not in source
    assert "Indigo-Echo" not in source
    assert "add_memory(" not in source
