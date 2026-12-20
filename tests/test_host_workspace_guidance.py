"""BUG-076: a host that starts its bridge in '/' must get an actionable, cause-specific answer, never a silent wrong project.

Written first, run against the old code to fail, then the fix. Real ProjectRegistry, real handlers, scratch data.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.core.project_registry import ProjectRegistry
from src.mcp.server import ElefanteMCPServer


def _server(tmp_path: Path, monkeypatch, cwd: str) -> tuple[ElefanteMCPServer, Path, Path]:
    alpha = tmp_path / "company" / "alpha"
    beta = tmp_path / "company" / "beta"
    alpha.mkdir(parents=True)
    beta.mkdir(parents=True)
    registry = ProjectRegistry(tmp_path / "data" / "projects.json")
    registry.register("Alpha", alpha)
    registry.register("Beta", beta)
    registry.set_mode("strict")
    server = ElefanteMCPServer()
    server._project_registry = registry
    monkeypatch.setattr(
        server,
        "_request_provenance",
        lambda: {
            "tool": "cline",
            "instance_id": "bug-076",
            "session_id": "s",
            "cwd": cwd,
            "transport": "stdio",
        },
    )
    return server, alpha, beta


async def _tool_schemas(server: ElefanteMCPServer) -> dict[str, dict]:
    from mcp import types as mcp_types

    handler = server.server.request_handlers[mcp_types.ListToolsRequest]
    listing = await handler(mcp_types.ListToolsRequest(method="tools/list"))
    return {tool.name: tool.inputSchema for tool in listing.root.tools}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("cwd_kind", "expected_code", "must_say"),
    [
        ("filesystem_root", "PROJECT_ROOT_TOO_BROAD", "workspace"),
        ("home", "PROJECT_ROOT_TOO_BROAD", "workspace"),
        ("unregistered", "PROJECT_NOT_REGISTERED", "register"),
    ],
)
async def test_blocked_search_names_its_real_cause_and_the_recovery(
    tmp_path, monkeypatch, cwd_kind, expected_code, must_say
):
    cwd = {
        "filesystem_root": "/",
        "home": str(Path.home()),
        "unregistered": str(tmp_path),
    }[cwd_kind]
    (tmp_path / "x").mkdir(exist_ok=True)
    server, _, _ = _server(tmp_path, monkeypatch, cwd)

    result = await server._handle_search_memories({"query": "preferences", "include_conversation": False})

    assert result["status"] == "PROJECT_REQUIRED"
    assert result["error_code"] == expected_code  # the code is unchanged
    assert result["memory_read"] is False and result["memory_written"] is False
    assert must_say in result["error"].lower()
    # The fix: the text tells the agent HOW to recover, not only that it failed.
    assert "workspace=" in result["error"]


@pytest.mark.asyncio
async def test_blocked_recall_tells_the_agent_to_pass_workspace_and_stays_seven_fields(tmp_path, monkeypatch):
    server, _, _ = _server(tmp_path, monkeypatch, "/")

    blocked = await server._handle_recall({"question": "How does the user like answers?"})

    assert set(blocked) == {
        "success", "status", "context", "supplied_count", "abstained", "delivery_blocked", "read_only",
    }
    assert blocked["status"] == "blocked" and blocked["supplied_count"] == 0
    assert "No memory was read" in blocked["context"]
    assert "workspace=" in blocked["context"]


@pytest.mark.asyncio
async def test_passing_workspace_recovers_and_each_project_stays_separate(tmp_path, monkeypatch):
    """The recovery the message teaches must actually work, and must not leak between projects."""
    server, alpha, beta = _server(tmp_path, monkeypatch, "/")
    seen: list[tuple[str, str]] = []

    async def recall_context(question, *, project, workspace):
        from src.mcp.server import AnswerContext

        seen.append((project, workspace))
        return AnswerContext(text="# ctx", selected_count=0, omitted_count=0, selected_memory_ids=())

    monkeypatch.setattr(server, "_recall_answer_context", recall_context)

    for root in (alpha, beta):
        out = await server._handle_recall({"question": "q?", "workspace": str(root)})
        assert out["status"] != "blocked"

    assert seen == [
        (server._project_registry.resolve_workspace(str(alpha)).project.project_id, str(alpha.resolve())),
        (server._project_registry.resolve_workspace(str(beta)).project.project_id, str(beta.resolve())),
    ]
    assert seen[0][0] != seen[1][0]


@pytest.mark.asyncio
async def test_the_workspace_parameter_description_warns_that_the_host_directory_is_often_root(tmp_path, monkeypatch):
    server, _, _ = _server(tmp_path, monkeypatch, "/")
    schemas = await _tool_schemas(server)
    for tool in ("elefante-Memory", "elefante-Recall"):
        description = schemas[tool]["properties"]["workspace"]["description"].lower()
        assert "every call" in description, tool
        assert "'/'" in description or "filesystem root" in description, tool


def test_no_entry_pins_a_project_for_cline_or_pi():
    """Pinning cwd would make every call without workspace silently use ONE project. See BUG-076."""
    root = Path(__file__).resolve().parents[1]
    source = (root / "scripts" / "setup" / "configure_cursor_kiro.py").read_text(encoding="utf-8")
    assert 'include_cwd=host not in {"cline", "pi"}' in source
