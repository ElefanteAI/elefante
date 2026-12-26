"""Isolated lifecycle contracts for the DeepSeek Harness adapter.

Every test runs in a temp home. The real ~/.dsh is never read or written.
"""

import sys

import pytest
import yaml

from scripts.setup import configure_deepseek_harness as module
from scripts.setup.install_manifest import configured_surfaces, remove_unchanged_files

TEMPLATE = (
    "# Your patch layer for this dsh profile, applied after every bundle layer:\n"
    "# a top-level YAML array of loader patch entries (id-targeted config\n"
    "# overrides, disables, and insert lists; `!!js` expressions allowed).\n"
    "[]\n"
)
REAL_SHAPED = (
    "# Your patch layer for this dsh profile, applied after every bundle layer:\n"
    "# a top-level YAML array of loader patch entries (id-targeted config\n"
    "# overrides, disables, and insert lists; `!!js` expressions allowed).\n"
    "- id: ui-theme\n"
    '  name: "@deepseek-ai/dsh-client-ui-theme"\n'
    "  config:\n"
    "    preference: dark\n"
    "- id: ui-chat\n"
    '  name: "@deepseek-ai/dsh-client-ui-chat"\n'
    "  config:\n"
    "    startup: !!js |\n"
    "      return 1\n"
    "- id: agent-default-model\n"
    '  name: "@deepseek-ai/dsh-agent-default-model"\n'
    "  config:\n"
    "    model: deepseek-v4.1-flash\n"
)


def _patch(home, profile="desktop", text=TEMPLATE):
    path = home / ".dsh" / "profiles" / profile / "cordis.patch.yml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))
    return path


def _run(home, **kwargs):
    return module.configure_deepseek_harness(sys.executable, home=home, env={}, **kwargs)


def test_empty_template_is_replaced_and_restored_byte_for_byte(tmp_path):
    home = tmp_path / "home"
    path = _patch(home)

    assert _run(home) == {"desktop": "configured"}
    text = path.read_text(encoding="utf-8")
    assert text.startswith(TEMPLATE.rsplit("[]\n", 1)[0])
    assert module.START in text and module.END in text
    assert "\n[]\n" not in text
    assert module.item_count(sys.executable, path) == 1
    assert configured_surfaces(home) == {"deepseek-harness"}

    removed, preserved = remove_unchanged_files(home, apply=True)

    assert removed == [path] and preserved == []
    assert path.read_text(encoding="utf-8") == TEMPLATE
    assert module.item_count(sys.executable, path) == 0


def test_real_shaped_file_keeps_its_bytes_as_a_prefix_and_restores_exactly(tmp_path):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED)

    assert _run(home) == {"desktop": "configured"}
    assert path.read_text(encoding="utf-8").startswith(REAL_SHAPED)
    assert module.item_count(sys.executable, path) == 4

    removed, _ = remove_unchanged_files(home, apply=True)

    assert removed == [path]
    assert path.read_text(encoding="utf-8") == REAL_SHAPED


def test_file_without_a_final_newline_gets_one_and_restores_exactly(tmp_path):
    home = tmp_path / "home"
    original = REAL_SHAPED.rstrip("\n")
    path = _patch(home, text=original)

    assert _run(home) == {"desktop": "configured"}
    assert module.item_count(sys.executable, path) == 4
    remove_unchanged_files(home, apply=True)

    assert path.read_text(encoding="utf-8") == original


def test_second_install_changes_nothing(tmp_path):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED)
    assert _run(home) == {"desktop": "configured"}
    once = path.read_bytes()

    assert _run(home) == {"desktop": "already-present"}
    assert path.read_bytes() == once


def test_both_target_profiles_are_handled_and_others_are_ignored(tmp_path):
    home = tmp_path / "home"
    desktop = _patch(home, "desktop")
    web = _patch(home, "web", REAL_SHAPED)
    headless = _patch(home, "headless")
    headless_before = headless.read_bytes()

    assert _run(home) == {"desktop": "configured", "web": "configured"}
    assert headless.read_bytes() == headless_before
    remove_unchanged_files(home, apply=True)
    assert desktop.read_text(encoding="utf-8") == TEMPLATE
    assert web.read_text(encoding="utf-8") == REAL_SHAPED


@pytest.mark.parametrize(
    "text",
    [
        "",
        "# only a comment\n",
        TEMPLATE.replace("\n", "\r\n"),
        "key: value\n",
        "- id: [unclosed\n",
        TEMPLATE.rstrip("\n"),
    ],
    ids=["empty", "comments-only", "crlf", "not-a-list", "invalid-yaml", "template-no-newline"],
)
def test_unsafe_files_are_refused_and_left_byte_identical(tmp_path, text):
    home = tmp_path / "home"
    path = _patch(home, text=text)
    before = path.read_bytes()

    assert _run(home) == {"desktop": "refused"}
    assert path.read_bytes() == before
    assert not (home / ".elefante").exists()


def test_a_missing_profile_or_file_creates_nothing(tmp_path):
    home = tmp_path / "home"
    (home / ".dsh" / "profiles" / "desktop").mkdir(parents=True)
    before = sorted(p.relative_to(home) for p in home.rglob("*"))

    assert _run(home) == {}
    assert sorted(p.relative_to(home) for p in home.rglob("*")) == before
    assert not (home / ".elefante").exists()
    assert _run(tmp_path / "nowhere") == {}


def test_a_symlinked_patch_file_is_never_followed(tmp_path):
    home = tmp_path / "home"
    target = tmp_path / "real.yml"
    target.write_text(TEMPLATE, encoding="utf-8")
    link = home / ".dsh" / "profiles" / "desktop" / "cordis.patch.yml"
    link.parent.mkdir(parents=True)
    link.symlink_to(target)

    assert _run(home) == {}
    assert target.read_text(encoding="utf-8") == TEMPLATE


@pytest.mark.parametrize(
    "extra",
    [
        "- insert:\n    - id: mcp-server-elefante\n      name: mine\n",
        "- insert:\n    - id: my-row\n      config:\n        serverName: elefante\n",
    ],
    ids=["same-row-id", "same-server-name"],
)
def test_a_foreign_elefante_row_is_left_alone(tmp_path, extra):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED + extra)
    before = path.read_bytes()

    assert _run(home) == {"desktop": "preserved"}
    assert path.read_bytes() == before
    assert not (home / ".elefante").exists()


def test_a_user_edited_block_is_preserved_on_install_and_uninstall(tmp_path):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED)
    assert _run(home) == {"desktop": "configured"}
    edited = path.read_text(encoding="utf-8").replace("127.0.0.1:8765", "127.0.0.1:9999")
    path.write_text(edited, encoding="utf-8")

    assert _run(home) == {"desktop": "preserved"}
    removed, preserved = remove_unchanged_files(home, apply=True)

    assert removed == [] and preserved == [path]
    assert path.read_text(encoding="utf-8") == edited


def test_duplicate_markers_are_refused(tmp_path):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED + module.ROW + "\n" + module.ROW + "\n")
    before = path.read_bytes()

    assert _run(home) == {"desktop": "refused"}
    assert path.read_bytes() == before


def test_a_change_made_after_reading_aborts_the_write(tmp_path, monkeypatch):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED)
    changed = REAL_SHAPED + "- id: added-by-dsh\n  config: {}\n"
    real_count = module.item_count

    def count_then_change(python_cmd, target):
        result = real_count(python_cmd, target)
        target.write_text(changed, encoding="utf-8")  # DeepSeek Harness saves meanwhile
        return result

    monkeypatch.setattr(module, "item_count", count_then_change)

    assert _run(home) == {"desktop": "refused"}
    assert path.read_text(encoding="utf-8") == changed
    assert module.START not in changed


def test_nothing_is_written_when_validation_cannot_run(tmp_path):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED)
    before = path.read_bytes()

    results = module.configure_deepseek_harness(
        str(tmp_path / "no-such-python"), home=home, env={}
    )

    assert results == {"desktop": "refused"}
    assert path.read_bytes() == before


def test_the_home_is_dsh_home_when_set_and_otherwise_dot_dsh(tmp_path):
    home = tmp_path / "home"
    custom = tmp_path / "custom"
    path = custom / "profiles" / "web" / "cordis.patch.yml"
    path.parent.mkdir(parents=True)
    path.write_text(TEMPLATE, encoding="utf-8")
    _patch(home)  # the default home also has a file; it must be ignored

    results = module.configure_deepseek_harness(
        sys.executable, home=home, env={"DSH_HOME": str(custom)}
    )

    assert results == {"web": "configured"}
    assert module.START not in (home / ".dsh/profiles/desktop/cordis.patch.yml").read_text()
    assert module.is_configured(results) is True
    assert module.is_configured({}) is False
    assert module.is_configured({"desktop": "configured", "web": "refused"}) is False


def test_install_writes_authenticated_stdio_bridge_without_embedded_token(tmp_path):
    home = tmp_path / "home"
    path = _patch(home, text=REAL_SHAPED)

    assert _run(home) == {"desktop": "configured"}
    text = path.read_text(encoding="utf-8")
    assert "transport: stdio" in text
    assert "transport: streamable-http" not in text
    assert "src.mcp.stdio_bridge" in text
    assert "Authorization" not in text and "Bearer " not in text
    assert "X-Elefante-Client-Tool" not in text
    assert "ELEFANTE_CLIENT_TOOL: deepseek-harness" in text

    class Loader(yaml.SafeLoader):
        pass

    Loader.add_constructor(None, lambda loader, node: None)
    document = yaml.load(text, Loader=Loader)
    row = document[-1]["insert"][0]
    config = row["config"]
    repo_root = module._REPO_ROOT.resolve()
    assert row["id"] == "mcp-server-elefante"
    assert config == {
        "serverName": "elefante",
        "transport": "stdio",
        "command": sys.executable,
        "args": ["-m", "src.mcp.stdio_bridge"],
        "cwd": str(repo_root),
        "env": {
            "PYTHONPATH": str(repo_root),
            "ELEFANTE_CONFIG_PATH": str(repo_root / "config.yaml"),
            "ELEFANTE_DAEMON_URL": "http://127.0.0.1:8765/mcp/",
            "ELEFANTE_CLIENT_TOOL": "deepseek-harness",
        },
    }
    assert "token" not in str(config).casefold()


def test_unchanged_legacy_http_block_migrates_to_bridge_and_uninstalls_exactly(tmp_path):
    home = tmp_path / "home"
    legacy = REAL_SHAPED + module.LEGACY_ROW + "\n"
    path = _patch(home, text=legacy)

    assert _run(home) == {"desktop": "migrated"}
    text = path.read_text(encoding="utf-8")
    assert text.startswith(REAL_SHAPED)
    assert module.LEGACY_ROW not in text
    assert "src.mcp.stdio_bridge" in text and "transport: stdio" in text
    assert module.item_count(sys.executable, path) == 4

    assert _run(home) == {"desktop": "already-present"}
    removed, preserved = remove_unchanged_files(home, apply=True)
    assert removed == [path] and preserved == []
    assert path.read_text(encoding="utf-8") == REAL_SHAPED


def test_legacy_migration_from_empty_template_restores_placeholder(tmp_path):
    home = tmp_path / "home"
    legacy = TEMPLATE.replace("[]\n", module.LEGACY_ROW + "\n")
    path = _patch(home, text=legacy)

    assert _run(home) == {"desktop": "migrated"}
    assert "src.mcp.stdio_bridge" in path.read_text(encoding="utf-8")
    removed, _ = remove_unchanged_files(home, apply=True)
    assert removed == [path]
    assert path.read_text(encoding="utf-8") == TEMPLATE


def test_user_edited_legacy_http_block_is_preserved_not_migrated(tmp_path):
    home = tmp_path / "home"
    edited = module.LEGACY_ROW.replace("127.0.0.1:8765", "127.0.0.1:9999")
    legacy = REAL_SHAPED + edited + "\n"
    path = _patch(home, text=legacy)
    before = path.read_bytes()

    assert _run(home) == {"desktop": "preserved"}
    assert path.read_bytes() == before
