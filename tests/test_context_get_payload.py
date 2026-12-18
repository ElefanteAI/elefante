"""Contract tests for `elefante-ContextGet`'s compact payload and default limit.

Added with the PR that made ContextGet default to `limit=10` and drop embedding
vectors and null fields from its payload. Neither change had a test.
"""

import json

import pytest
from mcp import types as mcp_types

from src.mcp.server import ElefanteMCPServer, _compact_context_payload


def test_compact_context_payload_drops_embeddings_and_nulls_at_any_depth() -> None:
    payload = {
        "memories": [
            {
                "id": "m1",
                "content": "keep",
                "embedding": [0.1] * 768,
                "similarity_score": None,
                "metadata": {
                    "embedding": [0.2, 0.3],
                    "file_path": None,
                    "tags": ["a", None, "b"],
                    "nested": [{"embedding": [1], "note": "x", "gone": None}],
                },
            }
        ],
        "stats": {"embedding": [9], "count": 1, "missing": None},
    }

    compact = _compact_context_payload(payload)

    memory = compact["memories"][0]
    assert "embedding" not in memory
    assert "similarity_score" not in memory
    assert "embedding" not in memory["metadata"]
    assert "file_path" not in memory["metadata"]
    # None inside a list is a value, not a missing key: only dict keys are dropped.
    assert memory["metadata"]["tags"] == ["a", None, "b"]
    assert memory["metadata"]["nested"] == [{"note": "x"}]
    assert compact["stats"] == {"count": 1}
    # The embedding is the bulk of the payload, so dropping it must shrink it a lot.
    assert len(json.dumps(compact)) < len(json.dumps(payload)) / 10


def test_compact_context_payload_preserves_falsy_values_that_are_not_null() -> None:
    payload = {
        "count": 0,
        "ratio": 0.0,
        "flag": False,
        "text": "",
        "items": [],
        "mapping": {},
        "rows": [0, "", False],
    }

    assert _compact_context_payload(payload) == payload


def test_compact_context_payload_does_not_mutate_its_input() -> None:
    payload = {"memories": [{"id": "m1", "embedding": [1, 2], "gone": None}]}
    snapshot = json.loads(json.dumps(payload))

    _compact_context_payload(payload)

    assert payload == snapshot


def test_compact_context_payload_passes_scalars_through() -> None:
    assert _compact_context_payload("text") == "text"
    assert _compact_context_payload(0) == 0
    assert _compact_context_payload(None) is None
    assert _compact_context_payload([]) == []


def _context_get_server(monkeypatch, seen: dict) -> ElefanteMCPServer:
    class _Orchestrator:
        async def get_context(self, *, session_id, depth, limit):
            seen.update(session_id=session_id, depth=depth, limit=limit)
            return {
                "memories": [
                    {"id": "m1", "content": "keep", "embedding": [0.5] * 8, "gone": None}
                ],
                "entities": [],
                "relationships": [],
                "stats": {"memory_count": 1},
            }

    server = ElefanteMCPServer()

    async def _orchestrator():
        return _Orchestrator()

    monkeypatch.setattr(server, "_get_orchestrator", _orchestrator)
    return server


@pytest.mark.asyncio
async def test_context_get_defaults_to_ten_memories_and_returns_compact_payload(
    monkeypatch,
) -> None:
    seen: dict = {}
    server = _context_get_server(monkeypatch, seen)

    result = await server._handle_get_context({})

    assert seen == {"session_id": None, "depth": 2, "limit": 10}
    assert result["success"] is True
    assert result["context"]["memories"] == [{"id": "m1", "content": "keep"}]
    assert result["context"]["stats"] == {"memory_count": 1}


@pytest.mark.asyncio
async def test_context_get_honours_an_explicit_limit_and_depth(monkeypatch) -> None:
    seen: dict = {}
    server = _context_get_server(monkeypatch, seen)

    await server._handle_get_context({"limit": 37, "depth": 4})

    assert seen["limit"] == 37
    assert seen["depth"] == 4


@pytest.mark.asyncio
async def test_context_get_schema_default_matches_the_handler_default() -> None:
    server = ElefanteMCPServer()
    handler = server.server.request_handlers[mcp_types.ListToolsRequest]
    listing = await handler(mcp_types.ListToolsRequest(method="tools/list"))
    tool = next(t for t in listing.root.tools if t.name == "elefante-ContextGet")

    assert tool.inputSchema["properties"]["limit"]["default"] == 10
