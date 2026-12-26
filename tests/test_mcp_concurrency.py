"""Concurrent MCP invocation lifetime and graph-store close-boundary tests."""

from __future__ import annotations

import asyncio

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
