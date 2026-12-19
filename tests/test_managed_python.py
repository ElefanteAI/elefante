"""Tests for the checksum-verified private Python the installer can fetch."""

import hashlib
import importlib.util
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    path = ROOT / "scripts/setup/managed_python.py"
    spec = importlib.util.spec_from_file_location("managed_python_under_test", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


managed = _load()


def _tar_with_fake_uv(path: Path) -> str:
    source = path.parent / "uv-fake" / "uv"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_bytes(b"#!/bin/sh\necho fake\n")
    with tarfile.open(path, "w:gz") as archive:
        archive.add(source, arcname="uv-fake/uv")
    return hashlib.sha256(path.read_bytes()).hexdigest()


class _Response:
    def __init__(self, data: bytes):
        self._data = data

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, size=-1):
        data, self._data = (self._data[:size] if size >= 0 else self._data), b""
        return data


def test_every_supported_target_has_a_pinned_checksum():
    for name, (archive, digest) in managed.UV_ARCHIVES.items():
        assert archive.startswith("uv-") and name in archive
        assert len(digest) == 64 and int(digest, 16) >= 0


@pytest.mark.parametrize(
    ("system", "machine", "expected"),
    [
        ("Darwin", "arm64", "aarch64-apple-darwin"),
        ("Darwin", "x86_64", "x86_64-apple-darwin"),
        ("Linux", "x86_64", "x86_64-unknown-linux-gnu"),
        ("Linux", "aarch64", "aarch64-unknown-linux-gnu"),
        ("Windows", "AMD64", "x86_64-pc-windows-msvc"),
    ],
)
def test_target_selection(system, machine, expected):
    assert managed.uv_target(system, machine) == expected


@pytest.mark.parametrize(("system", "machine"), [("Plan9", "x86_64"), ("Linux", "riscv64")])
def test_unsupported_computers_fail_clearly(system, machine):
    with pytest.raises(managed.ManagedPythonError, match="Unsupported"):
        managed.uv_target(system, machine)


def test_tampered_archive_is_refused(tmp_path):
    archive = tmp_path / "uv-fake.tar.gz"
    good = _tar_with_fake_uv(archive)
    managed.verify_archive(archive, good)

    archive.write_bytes(archive.read_bytes() + b"tamper")

    with pytest.raises(managed.ManagedPythonError, match="Checksum mismatch"):
        managed.verify_archive(archive, good)


def test_provision_refuses_a_download_that_does_not_match_the_pin(tmp_path):
    forged = tmp_path / "forged.tar.gz"
    _tar_with_fake_uv(forged)
    ran = []

    with pytest.raises(managed.ManagedPythonError, match="Checksum mismatch"):
        managed.provision_python(
            tmp_path / "private",
            target="aarch64-apple-darwin",
            opener=lambda url, timeout: _Response(forged.read_bytes()),
            runner=lambda *args, **kwargs: ran.append(args),
        )

    assert ran == [], "nothing from the forged archive may be executed"


def test_download_failure_is_reported_cleanly(tmp_path):
    def broken(url, timeout):
        raise OSError("network down")

    with pytest.raises(managed.ManagedPythonError, match="Could not download"):
        managed.provision_python(tmp_path / "private", target="aarch64-apple-darwin", opener=broken)


def test_archive_with_path_escape_is_rejected(tmp_path):
    archive = tmp_path / "evil.zip"
    with zipfile.ZipFile(archive, "w") as bundle:
        bundle.writestr("../outside.txt", "x")

    with pytest.raises(managed.ManagedPythonError, match="Unsafe path"):
        managed._extract(archive, tmp_path / "out")
    assert not (tmp_path / "outside.txt").exists()


def test_supported_python_range():
    expected = managed.SUPPORTED_MIN <= sys.version_info[:2] < managed.SUPPORTED_MAX_EXCLUSIVE
    assert managed.python_is_supported(sys.executable) == expected
    assert not managed.python_is_supported(str(Path("/nonexistent/python")))


def test_system_python_is_used_without_any_download(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(managed, "python_is_supported", lambda executable: True)
    monkeypatch.setattr(
        managed, "provision_python", lambda *a, **k: pytest.fail("must not download")
    )

    code = managed.main(["--private-root", str(tmp_path), "--system-python", "/usr/bin/python3"])

    assert code == 0
    assert capsys.readouterr().out.strip() == "/usr/bin/python3"


def test_main_reports_failure_with_a_nonzero_exit(tmp_path, capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise managed.ManagedPythonError("no network")

    monkeypatch.setattr(managed, "provision_python", fail)

    assert managed.main(["--private-root", str(tmp_path)]) == 1
    assert "[ERROR] no network" in capsys.readouterr().err


def test_provision_runs_uv_and_returns_a_python_that_starts(tmp_path, monkeypatch):
    """The pinned digest is replaced by the fake archive's own, so it verifies."""
    archive = tmp_path / "uv-aarch64-apple-darwin.tar.gz"
    digest = _tar_with_fake_uv(archive)
    pins = dict(managed.UV_ARCHIVES)
    pins["aarch64-apple-darwin"] = (pins["aarch64-apple-darwin"][0], digest)
    monkeypatch.setattr(managed, "UV_ARCHIVES", pins)
    calls = []

    def runner(command, **kwargs):
        calls.append(command[1:4])
        if command[1:3] == ["python", "find"]:
            return subprocess.CompletedProcess(command, 0, stdout=sys.executable + "\n", stderr="")
        return subprocess.CompletedProcess(command, 0, stdout="", stderr="")

    found = managed.provision_python(
        tmp_path / "private",
        target="aarch64-apple-darwin",
        opener=lambda url, timeout: _Response(archive.read_bytes()),
        runner=runner,
    )

    assert found == sys.executable
    assert ["python", "install", managed.MANAGED_PYTHON_VERSION, "--no-bin"][:3] in calls


def test_failed_python_install_surfaces_the_reason(tmp_path, monkeypatch):
    archive = tmp_path / "uv-aarch64-apple-darwin.tar.gz"
    digest = _tar_with_fake_uv(archive)
    pins = dict(managed.UV_ARCHIVES)
    pins["aarch64-apple-darwin"] = (pins["aarch64-apple-darwin"][0], digest)
    monkeypatch.setattr(managed, "UV_ARCHIVES", pins)

    def runner(command, **kwargs):
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="disk is full")

    with pytest.raises(managed.ManagedPythonError, match="disk is full"):
        managed.provision_python(
            tmp_path / "private",
            target="aarch64-apple-darwin",
            opener=lambda url, timeout: _Response(archive.read_bytes()),
            runner=runner,
        )



def test_windows_script_pins_the_same_hashes_and_versions_as_the_python_module():
    """managed_python.ps1 is a hand-kept twin; a drift would pin different bytes."""
    script = (ROOT / "scripts/setup/managed_python.ps1").read_text(encoding="utf-8")

    assert f"$UvVersion = '{managed.UV_VERSION}'" in script
    assert f"$PythonVersion = '{managed.MANAGED_PYTHON_VERSION}'" in script
    for target in ("x86_64-pc-windows-msvc", "aarch64-pc-windows-msvc"):
        name, digest = managed.UV_ARCHIVES[target]
        assert name in script
        assert digest in script
    assert "Get-FileHash -Algorithm SHA256" in script
    assert script.index("Get-FileHash") < script.index("Expand-Archive")
