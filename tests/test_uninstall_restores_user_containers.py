"""Uninstall must give a host's JSON file back as the user had it, including their own empty containers."""

import json

import pytest

from scripts.setup import (
    configure_additional_hosts as additional,
    configure_antigravity as antigravity,
    configure_cursor_kiro as json_hosts,
    configure_vscode_bob as vscode,
)
from scripts.setup.install_manifest import remove_unchanged_files

# The exact bytes several hosts ship: an empty `mcpServers` object, written by json.dump(indent=2).
EMPTY_SERVERS = '{\n  "mcpServers": {}\n}\n'


def _roundtrip(tmp_path, original: str, install):
    home = tmp_path / "home"
    path = install(home, original)
    assert path.read_text(encoding="utf-8") != original
    removed, preserved = remove_unchanged_files(home, apply=True)
    assert removed == [path] and preserved == []
    return path


def _json_host(host, relative):
    def install(home, original):
        path = home / relative
        path.parent.mkdir(parents=True)
        path.write_text(original, encoding="utf-8")
        assert json_hosts.configure_detected_hosts(
            home.parent, "/tmp/python", home=home, selected={host}, which=lambda _name: "/x"
        ) == {host: True}
        return path

    return install


def _copilot(home, original):
    path = home / ".copilot" / "mcp-config.json"
    path.parent.mkdir(parents=True)
    path.write_text(original, encoding="utf-8")
    assert vscode.configure_copilot_mcp_config(path, home.parent, "/tmp/python", manifest_home=home)
    return path


def _antigravity(home, original, monkeypatch=None):
    path = home / ".gemini" / "config" / "mcp_config.json"
    path.parent.mkdir(parents=True)
    path.write_text(original, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("host", "relative"),
    [
        ("cline", ".cline/data/settings/cline_mcp_settings.json"),
        ("pi", ".pi/agent/mcp.json"),
        ("cursor", ".cursor/mcp.json"),
    ],
)
def test_json_hosts_restore_a_users_empty_mcp_servers_object(tmp_path, host, relative):
    path = _roundtrip(tmp_path, EMPTY_SERVERS, _json_host(host, relative))

    assert path.read_text(encoding="utf-8") == EMPTY_SERVERS


def test_copilot_registration_restores_a_users_empty_mcp_servers_object(tmp_path):
    path = _roundtrip(tmp_path, EMPTY_SERVERS, _copilot)

    assert path.read_text(encoding="utf-8") == EMPTY_SERVERS


def test_zed_restores_a_users_empty_context_servers_object(tmp_path):
    original = '{\n  "context_servers": {}\n}\n'

    def install(home, text):
        path = home / ".config" / "zed" / "settings.json"
        path.parent.mkdir(parents=True)
        path.write_text(text, encoding="utf-8")
        assert additional.configure_zed(path, home.parent, "/tmp/python", manifest_home=home)
        return path

    assert _roundtrip(tmp_path, original, install).read_text(encoding="utf-8") == original


def test_antigravity_restores_a_users_empty_mcp_servers_object(tmp_path, monkeypatch):
    home = tmp_path / "home"
    path = _antigravity(home, EMPTY_SERVERS)
    monkeypatch.setattr(antigravity, "get_antigravity_config_path", lambda: path)
    monkeypatch.setattr(antigravity.Path, "home", classmethod(lambda cls: home))
    assert antigravity.configure_mcp([]) is True

    removed, _ = remove_unchanged_files(home, apply=True)

    assert removed == [path]
    assert path.read_text(encoding="utf-8") == EMPTY_SERVERS


@pytest.mark.parametrize(
    "original",
    ['{}\n', '{\n  "theme": "dark"\n}\n'],
    ids=["empty-document", "other-settings-only"],
)
def test_a_container_the_installer_created_is_still_removed(tmp_path, original):
    """The fix must not turn into 'never remove a container': ours are removed again."""
    path = _roundtrip(tmp_path, original, _json_host("pi", ".pi/agent/mcp.json"))

    assert json.loads(path.read_text(encoding="utf-8")) == json.loads(original)
    assert "mcpServers" not in path.read_text(encoding="utf-8")


def test_a_user_server_next_to_ours_survives_and_the_container_stays(tmp_path):
    original = json.dumps({"mcpServers": {"other": {"command": "x"}}}, indent=2) + "\n"

    path = _roundtrip(tmp_path, original, _json_host("cline", ".cline/data/settings/cline_mcp_settings.json"))

    assert json.loads(path.read_text(encoding="utf-8")) == {"mcpServers": {"other": {"command": "x"}}}
