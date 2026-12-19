# ─────────────────────────────────────────────────────────────────────────────
# MODULE  : scripts/setup/managed_python.py
# PURPOSE : Give the customer installer a Python 3.11-3.13 when the computer has
#           none, so install does not stop at "Python is required".
# ROLE    : Standard library only. Called before the real installer runs.
# TOUCHED : When the pinned uv release, its checksums, or the Python version change.
# SAFETY  : The downloaded uv archive must match a SHA-256 pinned in this file, or
#           nothing in it is executed. Everything goes to a private folder under
#           the Elefante home; nothing is installed system-wide.
# ─────────────────────────────────────────────────────────────────────────────
"""Fetch a private, checksum-verified Python through a pinned ``uv`` release."""

from __future__ import annotations

import hashlib
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

UV_VERSION = "0.11.7"
MANAGED_PYTHON_VERSION = "3.12"
SUPPORTED_MIN = (3, 11)
SUPPORTED_MAX_EXCLUSIVE = (3, 14)

# SHA-256 of the release archives, from the .sha256 files published next to each
# asset at https://github.com/astral-sh/uv/releases/tag/0.11.7. The macOS arm64
# archive was also downloaded and hashed here; it matched.
UV_ARCHIVES: dict[str, tuple[str, str]] = {
    "aarch64-apple-darwin": (
        "uv-aarch64-apple-darwin.tar.gz",
        "66e37d91f839e12481d7b932a1eccbfe732560f42c1cfb89faddfa2454534ba8",
    ),
    "x86_64-apple-darwin": (
        "uv-x86_64-apple-darwin.tar.gz",
        "0a4bc8fcde4974ea3560be21772aeecab600a6f43fa6e58169f9fa7b3b71d302",
    ),
    "x86_64-unknown-linux-gnu": (
        "uv-x86_64-unknown-linux-gnu.tar.gz",
        "6681d691eb7f9c00ac6a3af54252f7ab29ae72f0c8f95bdc7f9d1401c23ea868",
    ),
    "aarch64-unknown-linux-gnu": (
        "uv-aarch64-unknown-linux-gnu.tar.gz",
        "f2ee1cde9aabb4c6e43bd3f341dadaf42189a54e001e521346dc31547310e284",
    ),
    "x86_64-pc-windows-msvc": (
        "uv-x86_64-pc-windows-msvc.zip",
        "fe0c7815acf4fc45f8a5eff58ed3cf7ae2e15c3cf1dceadbd10c816ec1690cc1",
    ),
    "aarch64-pc-windows-msvc": (
        "uv-aarch64-pc-windows-msvc.zip",
        "1387e1c94e15196351196b79fce4c1e6f4b30f19cdaaf9ff85fbd6b046018aa2",
    ),
}
DOWNLOAD_BASE = f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}"


class ManagedPythonError(RuntimeError):
    """Raised when a private Python cannot be provided safely."""


def uv_target(system: str | None = None, machine: str | None = None) -> str:
    """Return the uv release target for this computer, or raise."""
    system = (system or platform.system()).lower()
    machine = (machine or platform.machine()).lower()
    arch = {"arm64": "aarch64", "aarch64": "aarch64", "x86_64": "x86_64", "amd64": "x86_64"}.get(machine)
    if arch is None:
        raise ManagedPythonError(f"Unsupported processor for the bundled Python: {machine}")
    triple = {
        "darwin": f"{arch}-apple-darwin",
        "linux": f"{arch}-unknown-linux-gnu",
        "windows": f"{arch}-pc-windows-msvc",
    }.get(system)
    if triple is None or triple not in UV_ARCHIVES:
        raise ManagedPythonError(f"Unsupported system for the bundled Python: {system} {machine}")
    return triple


def python_is_supported(executable: str) -> bool:
    """True when ``executable`` is a working Python 3.11 to 3.13."""
    try:
        result = subprocess.run(
            [executable, "-c", "import sys; print(sys.version_info[0], sys.version_info[1])"],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        major, minor = (int(part) for part in result.stdout.split()[:2])
    except (OSError, ValueError, subprocess.SubprocessError):
        return False
    return SUPPORTED_MIN <= (major, minor) < SUPPORTED_MAX_EXCLUSIVE


def verify_archive(path: Path, expected_sha256: str) -> None:
    """Raise unless the file's SHA-256 equals ``expected_sha256``."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != expected_sha256:
        raise ManagedPythonError(
            f"Checksum mismatch for {path.name}; refusing to run it. "
            f"expected {expected_sha256}, got {digest.hexdigest()}"
        )


def _safe_member(name: str) -> bool:
    return not Path(name).is_absolute() and ".." not in Path(name).parts


def _extract(archive: Path, destination: Path) -> Path:
    """Extract the uv archive and return the path of the ``uv`` program."""
    destination.mkdir(parents=True, exist_ok=True)
    if archive.suffix == ".zip":
        with zipfile.ZipFile(archive) as bundle:
            if not all(_safe_member(name) for name in bundle.namelist()):
                raise ManagedPythonError("Unsafe path inside the uv archive")
            bundle.extractall(destination)
    else:
        with tarfile.open(archive) as bundle:
            for member in bundle.getmembers():
                if not _safe_member(member.name):
                    raise ManagedPythonError("Unsafe path inside the uv archive")
                if not (member.isfile() or member.isdir()):
                    raise ManagedPythonError("Unexpected entry type inside the uv archive")
            bundle.extractall(destination)
    name = "uv.exe" if os.name == "nt" else "uv"
    matches = sorted(destination.rglob(name))
    if not matches:
        raise ManagedPythonError("uv program not found in the downloaded archive")
    if os.name != "nt":
        matches[0].chmod(0o755)
    return matches[0]


def _download(url: str, destination: Path, *, opener=urllib.request.urlopen) -> None:
    try:
        with opener(url, timeout=120) as response, destination.open("wb") as handle:
            shutil.copyfileobj(response, handle)
    except OSError as error:
        raise ManagedPythonError(f"Could not download {url}: {error}") from error


def _run_uv(runner, uv: Path, arguments: list[str], environment: dict[str, str], timeout: int):
    return runner(
        [str(uv), *arguments],
        env=environment,
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )


def provision_python(
    private_root: Path,
    *,
    target: str | None = None,
    opener=urllib.request.urlopen,
    runner=subprocess.run,
) -> str:
    """Install a private Python under ``private_root`` and return its path.

    The uv archive is verified against the pinned checksum before anything in it
    runs. Python itself is then fetched by uv into ``private_root/python``.
    """
    target = target or uv_target()
    archive_name, expected = UV_ARCHIVES[target]
    private_root = Path(private_root)
    private_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=private_root) as scratch_name:
        scratch = Path(scratch_name)
        archive = scratch / archive_name
        _download(f"{DOWNLOAD_BASE}/{archive_name}", archive, opener=opener)
        verify_archive(archive, expected)
        uv = _extract(archive, scratch / "uv")
        environment = {
            **os.environ,
            "UV_PYTHON_INSTALL_DIR": str(private_root / "python"),
            "UV_NO_CONFIG": "1",
            "UV_CACHE_DIR": str(scratch / "cache"),
        }
        installed = _run_uv(
            runner, uv, ["python", "install", MANAGED_PYTHON_VERSION, "--no-bin"], environment, 600
        )
        if installed.returncode != 0:
            tail = (installed.stderr or "").strip()[-300:]
            raise ManagedPythonError(f"uv could not install Python: {tail}")
        found = _run_uv(
            runner, uv, ["python", "find", MANAGED_PYTHON_VERSION, "--managed-python"], environment, 60
        )
        lines = (found.stdout or "").strip().splitlines()
        executable = lines[-1] if found.returncode == 0 and lines else ""
        if not executable or not python_is_supported(executable):
            raise ManagedPythonError("The private Python did not start; nothing was changed")
        return executable


def main(argv: list[str] | None = None) -> int:
    """Print a supported Python for the installer, provisioning one if needed."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--private-root", required=True, help="Folder for the private Python")
    parser.add_argument("--system-python", default="", help="A Python already found on this computer")
    arguments = parser.parse_args(argv)
    if arguments.system_python and python_is_supported(arguments.system_python):
        print(arguments.system_python)
        return 0
    try:
        print(provision_python(Path(arguments.private_root)))
    except ManagedPythonError as error:
        print(f"[ERROR] {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

