"""Loopback MCP authentication shared by the daemon, bridge, and clients.

The daemon binds only to 127.0.0.1, but loopback is not an authorization
boundary: any local process and any web page the user's browser visits can
reach a loopback port. The MCP transport therefore requires a random bearer
token from a user-owned file, rejects browser Origin headers, and accepts only
loopback Host names.
"""

from __future__ import annotations

import hmac
import os
from pathlib import Path
import secrets
from urllib.parse import urlsplit


TOKEN_FILENAME = "daemon.token"
MIN_TOKEN_BYTES = 32
ALLOWED_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def daemon_token_path() -> Path:
    """Return the shared token path (override for tests or custom installs)."""
    explicit = os.environ.get("ELEFANTE_DAEMON_TOKEN_FILE", "").strip()
    if explicit:
        return Path(explicit).expanduser()
    return Path.home() / ".elefante" / TOKEN_FILENAME


def daemon_auth_enabled() -> bool:
    """Bearer authentication is on by default; an explicit opt-out exists."""
    return os.environ.get("ELEFANTE_DAEMON_AUTH", "").strip().lower() not in {
        "0",
        "off",
        "false",
        "disabled",
    }


def _validate_token(token: str) -> str:
    token = token.strip()
    if len(token) < MIN_TOKEN_BYTES:
        raise RuntimeError("Elefante daemon token must contain at least 32 characters")
    if any(character.isspace() or ord(character) < 33 or ord(character) > 126 for character in token):
        raise RuntimeError("Elefante daemon token contains unsupported characters")
    return token


def _read_token_file(path: Path) -> str:
    if path.is_symlink():
        raise RuntimeError("Elefante daemon token file must not be a symbolic link")
    if not path.is_file():
        raise RuntimeError("Elefante daemon token path is not a regular file")
    if os.name == "posix":
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:
            os.chmod(path, 0o600)
    return _validate_token(path.read_text(encoding="utf-8"))


def load_or_create_daemon_token(path: Path | None = None) -> str:
    """Load the stable local MCP token, creating it atomically with 0600 mode."""
    explicit = os.environ.get("ELEFANTE_DAEMON_TOKEN", "").strip()
    if explicit:
        return _validate_token(explicit)
    token_path = path or daemon_token_path()
    token_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if token_path.exists() or token_path.is_symlink():
        return _read_token_file(token_path)

    token = secrets.token_urlsafe(32)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    try:
        descriptor = os.open(token_path, flags, 0o600)
    except FileExistsError:
        # Two processes may start together; both must end up with the same
        # already-created token.
        return _read_token_file(token_path)
    try:
        os.write(descriptor, (token + "\n").encode("ascii"))
        os.fsync(descriptor)
    finally:
        os.close(descriptor)
    if os.name == "posix":
        os.chmod(token_path, 0o600)
    return token


def read_daemon_token(path: Path | None = None) -> str | None:
    """Read the token for a client; missing or invalid files return None.

    The explicit environment variable is useful for supervised deployments and
    tests. Clients do not create tokens: only the daemon owns the secret file.
    """
    explicit = os.environ.get("ELEFANTE_DAEMON_TOKEN", "").strip()
    if explicit:
        return _validate_token(explicit)
    try:
        return _read_token_file(path or daemon_token_path())
    except (FileNotFoundError, RuntimeError, OSError):
        return None


def bearer_matches(authorization: str, expected: str) -> bool:
    """Constant-time bearer match; malformed headers never authenticate."""
    scheme, separator, credential = authorization.partition(" ")
    if not separator or scheme.lower() != "bearer":
        return False
    supplied = credential.strip()
    if not supplied:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))


def _host_name(host_header: str) -> str:
    value = host_header.strip().lower()
    if value.startswith("["):
        closing = value.find("]")
        return value[1:closing] if closing > 0 else ""
    if value.count(":") == 1:
        value = value.rsplit(":", 1)[0]
    return value


def _host_from_url(url: str) -> str:
    parsed = urlsplit(url)
    return (parsed.hostname or "").lower()


def request_host_allowed(host_header: str, url: str = "") -> bool:
    """Accept loopback Host names, including the port of the configured URL."""
    name = _host_name(host_header) or _host_from_url(url)
    return name in ALLOWED_HOSTS
