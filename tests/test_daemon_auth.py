"""Loopback MCP bearer, Host, and Origin boundary tests."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from src.mcp import daemon, daemon_auth, stdio_bridge


TOKEN = "test-token-" + ("a" * 40)


async def _invoke(inner, *, path="/mcp", headers=()):
    calls: list[str] = []
    sent: list[dict] = []

    async def app(scope, receive, send):
        calls.append(scope.get("path", ""))
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    scope = {
        "type": "http",
        "method": "POST",
        "path": path,
        "headers": [(name.lower().encode(), value.encode()) for name, value in headers],
    }

    async def send(message):
        sent.append(message)

    await daemon.DaemonAuthMiddleware(app, token=TOKEN)(scope, None, send)
    return calls, sent


def _status(sent: list[dict]) -> int:
    return sent[0]["status"]


@pytest.mark.asyncio
async def test_mcp_auth_accepts_only_loopback_native_bearer_requests():
    allowed = [
        ("Host", "127.0.0.1:8765"),
        ("Host", "localhost:8765"),
        ("Host", "[::1]:8765"),
    ]
    for host in allowed:
        calls, sent = await _invoke(
            None,
            headers=[host, ("Authorization", f"Bearer {TOKEN}")],
        )
        assert calls == ["/mcp"], host
        assert _status(sent) == 204

    calls, sent = await _invoke(
        None,
        headers=[("Host", "127.0.0.1:8765"), ("Authorization", "Bearer wrong")],
    )
    assert calls == []
    assert _status(sent) == 401
    assert sent[0]["headers"] and any(
        name.lower() == b"www-authenticate" for name, _ in sent[0]["headers"]
    )

    calls, sent = await _invoke(None, headers=[("Host", "127.0.0.1:8765")])
    assert calls == []
    assert _status(sent) == 401

    calls, sent = await _invoke(
        None,
        headers=[
            ("Host", "127.0.0.1:8765"),
            ("Origin", "https://evil.example"),
            ("Authorization", f"Bearer {TOKEN}"),
        ],
    )
    assert calls == []
    assert _status(sent) == 403

    calls, sent = await _invoke(
        None,
        headers=[("Host", "evil.example:8765"), ("Authorization", f"Bearer {TOKEN}")],
    )
    assert calls == []
    assert _status(sent) == 403

    # Native bridge identities without Origin/Host spoofing work.
    calls, sent = await _invoke(
        None,
        headers=[
            ("Host", "127.0.0.1:8765"),
            ("Authorization", f"Bearer {TOKEN}"),
            ("X-Elefante-Client-Tool", "codex"),
        ],
    )
    assert calls == ["/mcp"] and _status(sent) == 204


@pytest.mark.asyncio
async def test_auth_guard_leaves_health_and_control_on_their_own_policies():
    for path in ("/health", "/control/session", "/other"):
        calls, sent = await _invoke(None, path=path, headers=[("Host", "127.0.0.1:8765")])
        assert calls == [path], path
        assert _status(sent) == 204

    for path in ("/events/surface", "/events/usage"):
        calls, sent = await _invoke(None, path=path, headers=[("Host", "127.0.0.1:8765")])
        assert calls == []
        assert _status(sent) == 401
        calls, sent = await _invoke(
            None,
            path=path,
            headers=[("Host", "127.0.0.1:8765"), ("Authorization", f"Bearer {TOKEN}")],
        )
        assert calls == [path]
        assert _status(sent) == 204


def test_token_file_is_private_stable_and_not_a_symlink(tmp_path, monkeypatch):
    path = tmp_path / "private" / daemon_auth.TOKEN_FILENAME
    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN_FILE", str(path))

    token = daemon_auth.load_or_create_daemon_token()
    assert len(token) >= 43
    assert path.read_text().strip() == token
    assert path.parent.stat().st_mode & 0o077 == 0
    assert path.stat().st_mode & 0o777 == 0o600
    assert daemon_auth.load_or_create_daemon_token() == token
    assert daemon_auth.read_daemon_token() == token

    # Tighten an accidentally permissive file instead of trusting it.
    os.chmod(path, 0o644)
    assert daemon_auth.load_or_create_daemon_token() == token
    assert path.stat().st_mode & 0o777 == 0o600

    link = tmp_path / "linked.token"
    link.symlink_to(path)
    with pytest.raises(RuntimeError, match="symbolic link"):
        daemon_auth.load_or_create_daemon_token(link)


def test_explicit_environment_token_and_malformed_files(tmp_path, monkeypatch):
    path = tmp_path / "daemon.token"
    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN_FILE", str(path))
    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN", TOKEN)
    assert daemon_auth.read_daemon_token() == TOKEN
    assert daemon_auth.load_or_create_daemon_token() == TOKEN
    assert not path.exists()

    monkeypatch.delenv("ELEFANTE_DAEMON_TOKEN")
    path.write_text("short\n")
    assert daemon_auth.read_daemon_token() is None
    with pytest.raises(RuntimeError, match="32 characters"):
        daemon_auth.load_or_create_daemon_token(path)

    assert daemon_auth.bearer_matches(f"Bearer {TOKEN}", TOKEN)
    assert daemon_auth.bearer_matches(f"bearer {TOKEN}", TOKEN)
    assert not daemon_auth.bearer_matches(TOKEN, TOKEN)
    assert not daemon_auth.bearer_matches(f"Basic {TOKEN}", TOKEN)
    assert not daemon_auth.bearer_matches(f"Bearer {TOKEN} extra", TOKEN)


def test_stdio_bridge_sends_local_bearer_without_logging_it(tmp_path, monkeypatch):
    path = tmp_path / "daemon.token"
    path.write_text(TOKEN + "\n")
    os.chmod(path, 0o600)
    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN_FILE", str(path))
    monkeypatch.delenv("ELEFANTE_DAEMON_TOKEN", raising=False)

    headers = stdio_bridge.request_headers("session-a")
    assert headers["Authorization"] == f"Bearer {TOKEN}"
    assert headers["mcp-session-id"] == "session-a"
    assert TOKEN not in json.dumps(stdio_bridge.provenance_headers())

    path.unlink()
    assert "Authorization" not in stdio_bridge.request_headers()


def test_daemon_main_enables_auth_and_creates_private_token(tmp_path, monkeypatch):
    from src.dashboard import server as dashboard_server

    token_file = tmp_path / "elefante" / "daemon.token"
    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN_FILE", str(token_file))
    monkeypatch.delenv("ELEFANTE_DAEMON_AUTH", raising=False)
    monkeypatch.delenv("ELEFANTE_DAEMON_HOST", raising=False)
    monkeypatch.setattr(dashboard_server, "serve_dashboard_in_thread", lambda *, port: None)
    captured = {}
    monkeypatch.setattr(
        daemon.uvicorn,
        "run",
        lambda app, *, host, port, log_level: captured.update(app=app, host=host, port=port),
    )

    daemon.main()

    token = token_file.read_text().strip()
    assert len(token) >= 43
    assert token_file.stat().st_mode & 0o777 == 0o600
    assert isinstance(captured["app"], daemon.DaemonAuthMiddleware)
    assert captured["host"] == "127.0.0.1"


def test_daemon_main_explicit_auth_opt_out_is_honored(tmp_path, monkeypatch):
    from src.dashboard import server as dashboard_server

    token_file = tmp_path / "daemon.token"
    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN_FILE", str(token_file))
    monkeypatch.setenv("ELEFANTE_DAEMON_AUTH", "off")
    monkeypatch.delenv("ELEFANTE_DAEMON_HOST", raising=False)
    monkeypatch.setattr(dashboard_server, "serve_dashboard_in_thread", lambda *, port: None)
    captured = {}
    monkeypatch.setattr(
        daemon.uvicorn,
        "run",
        lambda app, *, host, port, log_level: captured.update(app=app),
    )

    daemon.main()

    assert not isinstance(captured["app"], daemon.DaemonAuthMiddleware)
    assert not token_file.exists()
