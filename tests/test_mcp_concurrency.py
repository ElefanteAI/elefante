"""Concurrent MCP invocation lifetime and graph-store close-boundary tests."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from mcp import types as mcp_types

from src.core import graph_store as graph_store_module
from src.mcp.server import ElefanteMCPServer


def _status_request() -> mcp_types.CallToolRequest:
    return mcp_types.CallToolRequest(
        params=mcp_types.CallToolRequestParams(
            name="elefante-SystemStatusGet",
            arguments={},
        )
    )


@pytest.mark.asyncio
async def test_concurrent_tool_calls_close_graph_store_only_after_last(monkeypatch):
    server = ElefanteMCPServer()
    started = 0
    release = asyncio.Event()
    events: list[str] = []

    async def slow_status(_arguments):
        nonlocal started
        started += 1
        events.append(f"start-{started}")
        if started >= 3:
            release.set()
        await release.wait()
        events.append(f"end-{started}")
        return {"success": True, "status": "ok"}

    monkeypatch.setattr(server, "_handle_get_system_status", slow_status)
    monkeypatch.setattr(
        graph_store_module,
        "close_graph_store",
        lambda: events.append("close"),
    )
    handler = server.server.request_handlers[mcp_types.CallToolRequest]

    responses = await asyncio.gather(*[handler(_status_request()) for _ in range(3)])

    assert len(responses) == 3
    assert started == 3
    # Every invocation began before the first close, and exactly one close
    # happened once all three had finished.
    assert events[-1] == "close"
    assert events.count("close") == 1
    assert events.index("close") > max(
        index for index, event in enumerate(events) if event.startswith("end-")
    )
    assert all(event.startswith(("start-", "end-")) for event in events[:-1])


@pytest.mark.asyncio
async def test_sequential_tool_calls_still_release_the_graph_store(monkeypatch):
    server = ElefanteMCPServer()
    events: list[str] = []

    async def quick_status(_arguments):
        events.append("call")
        return {"success": True, "status": "ok"}

    monkeypatch.setattr(server, "_handle_get_system_status", quick_status)
    monkeypatch.setattr(
        graph_store_module,
        "close_graph_store",
        lambda: events.append("close"),
    )
    handler = server.server.request_handlers[mcp_types.CallToolRequest]

    await handler(_status_request())
    await handler(_status_request())

    assert events == ["call", "close", "call", "close"]


@pytest.mark.asyncio
async def test_warmup_guard_keeps_graph_open_until_overlapping_tool_finishes(monkeypatch):
    server = ElefanteMCPServer()
    events: list[str] = []
    tool_started = asyncio.Event()
    warmup_done = asyncio.Event()
    monkeypatch.setattr(
        graph_store_module,
        "close_graph_store",
        lambda: events.append("close"),
    )

    async def overlapping_tool():
        async with server.active_work_guard():
            tool_started.set()
            await warmup_done.wait()
            events.append("tool-end")

    async def startup_warmup():
        await tool_started.wait()
        async with server.active_work_guard():
            events.append("warmup-end")
            warmup_done.set()

    await asyncio.gather(overlapping_tool(), startup_warmup())

    # Warmup finishing first must not close Kuzu while the tool still uses it.
    assert events == ["warmup-end", "tool-end", "close"]


@pytest.mark.asyncio
async def test_warmup_skips_baseline_writes_but_first_normal_recall_ensures_them(monkeypatch):
    from src.mcp import server as server_module

    baseline_calls = 0

    async def ensure_system_baseline():
        nonlocal baseline_calls
        baseline_calls += 1
        return {"success": True, "created": 0, "existing": 0}

    fake = SimpleNamespace(ensure_system_baseline=ensure_system_baseline)
    monkeypatch.setattr(server_module, "get_orchestrator", lambda: fake)
    server = object.__new__(ElefanteMCPServer)
    server.orchestrator = None
    server._system_baseline_ensured = False
    server.logger = SimpleNamespace(info=lambda *args, **kwargs: None)

    assert await server._get_orchestrator(ensure_baseline=False) is fake
    assert baseline_calls == 0
    assert await server._get_orchestrator() is fake
    assert baseline_calls == 1
    assert await server._get_orchestrator() is fake
    assert baseline_calls == 1
