# ─────────────────────────────────────────────────────────────────────────────
# TEST    : tests/test_dashboard_serializer.py
# PROVES  : Dashboard serialization correctness and launch safeguards; ensures
#           Memory objects are converted to valid dashboard node/edge JSON.
# RUN     : pytest tests/test_dashboard_serializer.py -v
# WHEN    : After changes to src/utils/dashboard_serializer.py or
#           update_dashboard_data.py node schema.
# ─────────────────────────────────────────────────────────────────────────────
"""Pytest coverage for dashboard serialization and launch safeguards."""

import re
import asyncio
import hashlib
import json
import importlib.util
import stat
import struct
from pathlib import Path
from types import SimpleNamespace

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from src.models.memory import (
    HealthStatus,
    InjectionPolicy,
    Memory,
    MemoryMetadata,
    MemoryStatus,
    MemoryType,
    RetentionPolicy,
    SourceType,
)
from src.mcp.server import ElefanteMCPServer
from src.utils.curation import assess_health, assess_health_from_raw
from src.utils.dashboard_serializer import (
    _derive_topic,
    _redact_secrets,
    connection_counts_from_edges,
    compute_live_score,
    compute_live_score_from_raw,
    health_summary_from_nodes,
    is_test_artifact,
    memory_to_dashboard_node,
    usage_summary_from_nodes,
)


def _load_showcase_builder():
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "scripts" / "demo" / "generate_showcase_snapshot.py"
    spec = importlib.util.spec_from_file_location("generate_showcase_snapshot", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.build_showcase_snapshot


def _load_dashboard_pipeline():
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "scripts" / "pipeline" / "update_dashboard_data.py"
    spec = importlib.util.spec_from_file_location("update_dashboard_data_timestamp", script_path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _sample_raw_metadata() -> dict:
    return {
        "memory_type": "preference",
        "created_at": "2025-05-01T12:00:00",
        "last_accessed": "2025-06-01T12:00:00",
        "access_count": 5,
    }


def _sample_memory() -> Memory:
    return Memory(
        content="Test preference about coding style",
        metadata=MemoryMetadata(
            memory_type=MemoryType.PREFERENCE,
            created_at=datetime(2025, 5, 1, 12, 0, 0),
            last_accessed=datetime(2025, 6, 1, 12, 0, 0),
            access_count=5,
            decay_rate=0.002,
            recall_cues=["How should answers be written?"],
            custom_metadata={"title": "Code Style | PEP8"},
        ),
    )


def test_compute_live_score_from_raw_returns_reasonable_range():
    score = compute_live_score_from_raw(_sample_raw_metadata())
    assert 20 < score < 95, f"Score {score} out of expected range"


def test_is_test_artifact_filters_known_patterns():
    assert is_test_artifact(content="elefante e2e test memory xyz", title="") is True
    assert is_test_artifact(content="[battery_test] something", title="") is True
    assert is_test_artifact(content="real memory about Python", title="My Pref") is False


def test_derive_topic_prefers_title_prefix_then_category_then_general():
    assert _derive_topic("Code Style | PEP8 rules", None) == "Code Style"
    assert _derive_topic("", "mycat") == "mycat"
    assert _derive_topic("", None) == "General"


def test_redact_secrets_removes_api_key_pattern():
    assert "sk-" not in _redact_secrets("key is sk-abcdefghijklmnopqrstuvwxyz")


def test_compute_live_score_for_memory_object_returns_reasonable_range():
    memory = _sample_memory()
    score = compute_live_score(memory)
    assert 20 < score < 95, f"Memory score {score} out of expected range"


def test_memory_to_dashboard_node_serializes_score_and_topic():
    memory = _sample_memory()
    score = compute_live_score(memory)
    node = memory_to_dashboard_node(memory)

    assert node is not None
    assert node["properties"]["score"] == score
    assert node["name"] == "Code Style | PEP8"
    assert node["properties"]["topic"] == "Code Style"
    assert node["properties"]["recall_cues"] == ["How should answers be written?"]


def test_health_assessment_reads_metadata_fields_and_is_explainable():
    now = datetime(2026, 8, 27, 12, 0, 0)
    memory = Memory(
        content="The current architecture decision is superseded.",
        metadata=MemoryMetadata(
            status=MemoryStatus.CONTRADICTORY,
            conflict_ids=[uuid4()],
            last_accessed=now - timedelta(days=120),
        ),
    )

    assessment = assess_health(memory, connection_count=4, now=now)

    assert assessment.status is HealthStatus.AT_RISK
    assert assessment.reason == "has an unresolved contradiction"
    assert assessment.days_since_access == 120
    assert assessment.connection_count == 4


@pytest.mark.parametrize(
    ("last_accessed", "connection_count", "expected"),
    [
        (datetime(2026, 8, 27, 12, 0, 0) - timedelta(days=91), 2, HealthStatus.STALE),
        (datetime(2026, 8, 27, 12, 0, 0), 0, HealthStatus.ORPHAN),
        (datetime(2026, 8, 27, 12, 0, 0) - timedelta(days=1), 2, HealthStatus.HEALTHY),
    ],
)
def test_health_assessment_applies_stale_orphan_and_healthy_rules(last_accessed, connection_count, expected):
    memory = Memory(
        content="A durable memory for health classification.",
        metadata=MemoryMetadata(last_accessed=last_accessed),
    )

    assert assess_health(
        memory,
        connection_count,
        now=datetime(2026, 8, 27, 12, 0, 0),
    ).status is expected


def test_raw_health_assessment_normalizes_timezone_and_status_values():
    assessment = assess_health_from_raw(
        {
            "status": "new",
            "conflict_ids": [],
            "superseded_by_id": None,
            "last_accessed": "2026-05-28T12:00:00+00:00",
        },
        connection_count=0,
        now=datetime(2026, 8, 27, 12, 0, 0, tzinfo=timezone.utc),
    )

    assert assessment.status is HealthStatus.STALE
    assert assessment.days_since_access == 91


def test_connection_counts_use_unique_snapshot_neighbors():
    counts = connection_counts_from_edges(
        {"memory-1", "memory-2"},
        [
            {"from": "memory-1", "to": "entity-1"},
            {"from": "memory-1", "to": "entity-1"},
            {"source": "memory-1", "target": "memory-2"},
            {"from": "memory-2", "to": "missing"},
        ],
        node_ids={"memory-1", "memory-2", "entity-1"},
    )

    assert counts == {"memory-1": 2, "memory-2": 1}


def test_usage_summary_aggregates_snapshot_access_history():
    summary = usage_summary_from_nodes(
        [
            {"id": "m1", "type": "memory", "properties": {"access_count": 4}},
            {"id": "m2", "type": "memory", "properties": {"access_count": 0}},
            {"id": "entity-1", "type": "entity", "properties": {"access_count": 99}},
            {"id": "m3", "type": "memory", "properties": {"access_count": "bad"}},
        ]
    )

    assert summary == {
        "total_accesses": 4,
        "retrieved_memories": 1,
        "never_retrieved": 2,
        "retrieval_rate": 33,
        "average_access_count": 1.3,
        "max_access_count": 4,
    }


def test_health_summary_is_deterministic_and_uses_snapshot_dimensions():
    now = datetime(2026, 8, 27, 12, 0, 0, tzinfo=timezone.utc)
    summary = health_summary_from_nodes(
        [
            {
                "id": "m1",
                "type": "memory",
                "created_at": now.isoformat(),
                "properties": {"topic": "code", "access_count": 2, "health_status": "healthy"},
            },
            {
                "id": "m2",
                "type": "memory",
                "created_at": (now - timedelta(days=90)).isoformat(),
                "properties": {"topic": "general", "access_count": 0, "health_status": "orphan"},
            },
            {"id": "entity-1", "type": "entity", "properties": {}},
        ],
        [{"from": "m1", "to": "entity-1"}],
        now=now,
    )

    assert summary == {
        "score": 50,
        "freshness": 50,
        "coverage": 50,
        "usage": 50,
        "connectivity": 50,
        "counts": {"healthy": 1, "orphan": 1},
    }


def test_memory_to_dashboard_node_emits_canonical_health_fields():
    node = memory_to_dashboard_node(
        _sample_memory(),
        connection_count=2,
        now=datetime(2025, 6, 2, 12, 0, 0),
    )

    assert node is not None
    assert node["properties"]["health_status"] == "healthy"
    assert node["properties"]["health_reason"] == "current and connected"
    assert node["properties"]["connection_count"] == 2


def test_memory_to_dashboard_node_uses_explicit_configured_backend_label():
    node = memory_to_dashboard_node(_sample_memory(), vector_source="sqlite")

    assert node is not None
    assert node["properties"]["storage_backend"] == "sqlite"


def test_memory_to_dashboard_node_exposes_bounded_product_control_metadata():
    conflict_id = uuid4()
    memory = Memory(
        content="Use the verified product contract.",
        metadata=MemoryMetadata(
            project="elefante",
            workspace="/private/workspaces/elefante",
            scope="project:elefante",
            source=SourceType.CODE_ANALYSIS,
            source_detail="src/product.py:42",
            verified=True,
            retention_policy=RetentionPolicy.PERMANENT,
            injection_policy=InjectionPolicy.RANKED,
            user_locked=True,
            conflict_ids=[conflict_id],
            custom_metadata={
                "conflict_resolution_history": [
                    {
                        "at": f"2026-08-29T18:00:{index:02d}+00:00",
                        "action": "supersede",
                        "winner_memory_id": str(uuid4()),
                        "loser_memory_id": str(uuid4()),
                        "reason": (
                            "token=abcdefghijklmnopqrstuvwxyz"
                            if index == 11
                            else f"review {index}"
                        ),
                        "invocation_mode": "user_directed",
                        "ignored": "must not leak",
                    }
                    for index in range(12)
                ],
                "verified_correction_history": [
                    {
                        "operation_id": str(uuid4()),
                        "at": f"2026-08-29T19:00:{index:02d}+00:00",
                        "action": "edit",
                        "reason": (
                            "token=abcdefghijklmnopqrstuvwxyz"
                            if index == 11
                            else f"correction {index}"
                        ),
                        "invocation_mode": "user_directed",
                        "memory_ids": {"target": str(uuid4())},
                        "ignored": "must not leak",
                    }
                    for index in range(12)
                ],
            },
        ),
    )

    node = memory_to_dashboard_node(memory, vector_source="sqlite")

    assert node is not None
    properties = node["properties"]
    assert properties["source"] == "code_analysis"
    assert properties["source_detail"] == "src/product.py:42"
    assert properties["storage_backend"] == "sqlite"
    assert properties["project"] == "elefante"
    assert properties["workspace"] == "/private/workspaces/elefante"
    assert properties["scope"] == "project:elefante"
    assert properties["retention_policy"] == "permanent"
    assert properties["injection_policy"] == "ranked"
    assert properties["user_locked"] is True
    assert properties["verified"] is True
    assert properties["conflict_ids"] == [str(conflict_id)]
    assert len(properties["conflict_resolution_history"]) == 10
    assert properties["conflict_resolution_history"][-1]["reason"] == (
        "token=[REDACTED]"
    )
    assert "ignored" not in properties["conflict_resolution_history"][-1]
    assert len(properties["verified_correction_history"]) == 10
    assert properties["verified_correction_history"][-1]["reason"] == (
        "token=[REDACTED]"
    )
    assert "target" in properties["verified_correction_history"][-1]["memory_ids"]
    assert "ignored" not in properties["verified_correction_history"][-1]


def test_raw_and_memory_scores_stay_close():
    raw_score = compute_live_score_from_raw(_sample_raw_metadata())
    memory_score = compute_live_score(_sample_memory())
    delta = abs(raw_score - memory_score)
    assert delta <= 3, f"Scores diverged too much: raw={raw_score} mem={memory_score}"


def test_dashboard_open_waits_for_readiness_before_browser_launch():
    repo_root = Path(__file__).resolve().parents[1]
    server_source = (repo_root / "src" / "mcp" / "server.py").read_text(encoding="utf-8")

    assert "def _wait_for_ready" in server_source
    assert "ready = _wait_for_ready(max_wait=15.0)" in server_source
    assert re.search(
        r"if ready:\n\s+try:\n\s+webbrowser\.open\(browser_url\)",
        server_source,
    )
    assert "Dashboard server is still starting on port" in server_source


def test_dashboard_refresh_forces_restart_of_existing_server():
    repo_root = Path(__file__).resolve().parents[1]
    server_source = (repo_root / "src" / "mcp" / "server.py").read_text(encoding="utf-8")

    assert "if force_restart and already_running:" in server_source
    assert "Dashboard restart requested: killing existing server process." in server_source
    assert "_kill_existing()" in server_source
    assert "already_running = False" in server_source
    assert "DASHBOARD_STARTED = False" in server_source


@pytest.mark.asyncio
async def test_live_dashboard_refresh_includes_usage_summary(monkeypatch, tmp_path):
    from src.utils import config

    requested_limits = []
    memory = Memory(
        content="Use SQLite for durable memory",
        metadata=MemoryMetadata(
            memory_type=MemoryType.DECISION,
            access_count=5,
        ),
    )

    class FakeVectorStore:
        async def get_all(self, limit=1000, offset=0):
            requested_limits.append((limit, offset))
            return [memory]

    class DictGraphStore:
        async def execute_query(self, query):
            if "MATCH (n:Entity)" in query:
                return [{
                    "n": {
                        "_label": "Entity",
                        "id": "entity-1",
                        "name": "Elefante product",
                        "type": "project",
                        "description": "Product context",
                        "created_at": "2026-08-30 12:00:00",
                        "props": "{}",
                    }
                }]
            return [{
                "a.id": str(memory.id),
                "b.id": "entity-1",
                "LABEL(r._ID,[RELATES_TO])": "RELATES_TO",
                "values": [str(memory.id), "entity-1", "RELATES_TO"],
            }]

    orchestrator = SimpleNamespace(
        vector_store=FakeVectorStore(),
        graph_store=DictGraphStore(),
    )
    dashboard_server = ElefanteMCPServer()

    async def fake_get_orchestrator():
        return orchestrator

    monkeypatch.setattr(dashboard_server, "_get_orchestrator", fake_get_orchestrator)
    current_config = config.get_config()
    monkeypatch.setattr(
        config,
        "get_config",
        lambda: SimpleNamespace(
            elefante=SimpleNamespace(
                data_dir=str(tmp_path),
                vector_store=current_config.elefante.vector_store,
            )
        ),
    )

    result = await dashboard_server._refresh_dashboard_snapshot()

    assert result["success"] is True
    assert requested_limits == [(1_000_000, 0)]
    snapshot_path = tmp_path / "dashboard_snapshot.json"
    snapshot = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert snapshot["schema_version"] == 2
    assert snapshot["generation_id"] == result["generation_id"]
    for field in ("generated_at", "project_registry_generated_at"):
        timestamp = datetime.fromisoformat(snapshot[field])
        assert timestamp.tzinfo is not None
        assert timestamp.utcoffset() == timedelta(0)
    assert snapshot["project_registry"] == {
        "status": "ready",
        "schema_version": 1,
        "mode": "compatibility",
        "revision": 0,
        "scope_policy": "isolated",
        "shared_across_projects": False,
        "projects": [],
    }
    assert stat.S_IMODE(snapshot_path.stat().st_mode) == 0o600
    assert list(tmp_path.glob(".dashboard_snapshot.json.*.tmp")) == []
    assert result["stats"]["usage"] == {
        "total_accesses": 5,
        "retrieved_memories": 1,
        "never_retrieved": 0,
        "retrieval_rate": 100,
        "average_access_count": 5.0,
        "max_access_count": 5,
    }
    assert any(node["id"] == "entity-1" for node in snapshot["nodes"])
    assert {
        "from": str(memory.id),
        "to": "entity-1",
        "label": "RELATES_TO",
        "type": "graph",
    } in snapshot["edges"]


@pytest.mark.asyncio
async def test_standalone_dashboard_snapshot_emits_utc_aware_timestamps(tmp_path, monkeypatch):
    module = _load_dashboard_pipeline()
    config = SimpleNamespace(
        elefante=SimpleNamespace(
            data_dir=str(tmp_path),
            vector_store=SimpleNamespace(type="sqlite"),
            graph_store=SimpleNamespace(database_path=str(tmp_path / "graph")),
        )
    )

    async def empty_records(*_args, **_kwargs):
        return {"ids": [], "documents": [], "metadatas": []}

    class EmptyGraphStore:
        def __init__(self, *_args, **_kwargs):
            pass

        async def execute_query(self, _query):
            return []

        def close(self):
            pass

    monkeypatch.setattr(module, "get_config", lambda: config)
    monkeypatch.setattr(module, "_configured_vector_records", empty_records)
    monkeypatch.setattr(module, "GraphStore", EmptyGraphStore)

    await module.main()

    snapshot = json.loads((tmp_path / "dashboard_snapshot.json").read_text(encoding="utf-8"))
    for field in ("generated_at", "project_registry_generated_at"):
        timestamp = datetime.fromisoformat(snapshot[field])
        assert timestamp.tzinfo is not None
        assert timestamp.utcoffset() == timedelta(0)


def test_dashboard_timestamp_producers_do_not_emit_naive_utc_strings():
    repo_root = Path(__file__).resolve().parents[1]
    server_source = (repo_root / "src" / "mcp" / "server.py").read_text(encoding="utf-8")
    pipeline_source = (repo_root / "scripts" / "pipeline" / "update_dashboard_data.py").read_text(encoding="utf-8")

    for source in (server_source, pipeline_source):
        assert "datetime.utcnow().isoformat()" not in source
        assert "datetime.now(timezone.utc).isoformat()" in source


def test_dashboard_frontend_retries_stats_and_snapshot_fetches():
    repo_root = Path(__file__).resolve().parents[1]
    store_source = (repo_root / "src" / "dashboard" / "ui" / "src" / "store.ts").read_text(encoding="utf-8")

    assert store_source.count("const maxRetries = 4;") >= 2
    assert store_source.count("1000 * Math.pow(2, attempt)") >= 2
    assert "fetch('/api/graph')" in store_source
    assert "fetch('/api/stats')" in store_source


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("snapshot", "error_code"),
    [
        (None, "PROJECT_SNAPSHOT_UNAVAILABLE"),
        ({"nodes": [], "edges": [], "stats": {}}, "PROJECT_REGISTRY_UNAVAILABLE"),
        (
            {
                "nodes": [],
                "edges": [],
                "stats": {},
                "project_registry": {"status": "ready", "mode": "strict"},
            },
            "PROJECT_REGISTRY_SNAPSHOT_INVALID",
        ),
    ],
)
async def test_dashboard_never_fabricates_project_compatibility(
    monkeypatch,
    snapshot,
    error_code,
):
    from src.dashboard import server as dashboard_app

    monkeypatch.setattr(dashboard_app, "_read_snapshot", lambda: snapshot)

    response = await dashboard_app.get_graph(limit=1000, space=None)

    assert response["project_registry"] == {
        "status": "unavailable",
        "schema_version": None,
        "mode": "invalid",
        "revision": None,
        "projects": [],
        "error_code": error_code,
    }


def test_dashboard_frontend_normalizes_production_edge_endpoints():
    repo_root = Path(__file__).resolve().parents[1]
    types_source = (repo_root / "src" / "dashboard" / "ui" / "src" / "types.ts").read_text(encoding="utf-8")
    graph_source = (repo_root / "src" / "dashboard" / "ui" / "src" / "components" / "KnowledgeGraph.tsx").read_text(encoding="utf-8")
    memories_source = (repo_root / "src" / "dashboard" / "ui" / "src" / "components" / "MemoriesTab.tsx").read_text(encoding="utf-8")

    assert "edge.source ?? edge.from" in types_source
    assert "edge.target ?? edge.to" in types_source
    assert "edgeEndpoints(" in graph_source
    assert "edgeEndpoints(e)" in memories_source


def test_dashboard_labels_snapshot_search_truthfully():
    repo_root = Path(__file__).resolve().parents[1]
    memories_source = (repo_root / "src" / "dashboard" / "ui" / "src" / "components" / "MemoriesTab.tsx").read_text(encoding="utf-8")

    assert "Snapshot search... (2+ characters)" in memories_source
    assert "snapshot results" in memories_source
    assert "Semantic search" not in memories_source
    assert "semantic results" not in memories_source


def test_dashboard_shell_uses_elefante_brand_assets_not_vite_defaults():
    repo_root = Path(__file__).resolve().parents[1]
    html = (repo_root / "src" / "dashboard" / "ui" / "index.html").read_text(encoding="utf-8")
    emblem = (repo_root / "src" / "dashboard" / "ui" / "public" / "elefante-emblem.png").read_bytes()

    assert "<title>Elefante Memory Intelligence</title>" in html
    assert 'href="/elefante-emblem.png"' in html
    assert "vite.svg" not in html
    assert emblem[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", emblem[16:24]) == (582, 458)
    assert hashlib.sha256(emblem).hexdigest() == (
        "06178da5ba2c145cb6b3516cdfc4e84c8695e0abc01d38a44cebc9a62ea46f6b"
    )


def test_showcase_snapshot_is_deterministic_grounded_and_contract_complete():
    build_showcase_snapshot = _load_showcase_builder()
    snapshot = build_showcase_snapshot()
    repeated = build_showcase_snapshot()

    assert snapshot == repeated
    assert snapshot["curation"] == {
        "purpose": "Elefante Memory Intelligence dashboard showcase",
        "product_baseline": f"v{__import__('src').__version__}",
        "deterministic": True,
        "synthetic_behavioral_metadata": True,
        "source_grounded_content": True,
        "contains_user_data": False,
        "disclaimer": "Counts and access history demonstrate the interface; they are not observed customer behavior or performance claims.",
    }
    assert snapshot["stats"] == {
        "total_nodes": 48,
        "memories": 37,
        "entities": 11,
        "edges": 95,
        "health": {
            "score": 89,
            "freshness": 62,
            "coverage": 100,
            "usage": 100,
            "connectivity": 100,
            "counts": {"at_risk": 2, "healthy": 35},
        },
        "usage": {
            "total_accesses": 709,
            "retrieved_memories": 37,
            "never_retrieved": 0,
            "retrieval_rate": 100,
            "average_access_count": 19.2,
            "max_access_count": 36,
        },
    }

    node_ids = {node["id"] for node in snapshot["nodes"]}
    assert len(node_ids) == 48
    assert all(edge["from"] in node_ids and edge["to"] in node_ids for edge in snapshot["edges"])
    assert snapshot["featured_chain"] == [
        "demo:daemon-assumption",
        "demo:kuzu-evidence",
        "demo:daemon-decision",
        "demo:bridge-guard",
    ]
    assert snapshot["project_registry"] == {
        "status": "ready",
        "schema_version": 1,
        "mode": "strict",
        "revision": 1,
        "projects": [
            {
                "project_id": "11111111-1111-4111-8111-111111111111",
                "name": "Elefante showcase",
                "root": "/showcase/elefante",
                "active": True,
                "root_status": "missing",
                "created_at": snapshot["generated_at"],
                "updated_at": snapshot["generated_at"],
            }
        ],
    }

    memories = [node for node in snapshot["nodes"] if node["type"] == "memory"]
    assert all(memory["properties"]["evidence"] for memory in memories)
    assert all(memory["properties"]["namespace"] == "showcase" for memory in memories)
    assert all(memory["properties"]["health_status"] in {"healthy", "at_risk"} for memory in memories)
    assert all(memory["properties"]["health_reason"] for memory in memories)
    assert all(memory["properties"]["connection_count"] >= 1 for memory in memories)
    corpus = json.dumps(snapshot).lower()
    assert "six signals" not in corpus
    assert "chromadb" not in corpus
    assert "migration" not in corpus

    memory_relationships = {
        (edge["from"], edge["to"], edge["label"])
        for edge in snapshot["edges"]
        if edge["from"].startswith("demo:") and edge["to"].startswith("demo:")
    }
    assert {
        (
            "demo:daemon-assumption",
            "demo:kuzu-evidence",
            "CHALLENGED_BY",
        ),
        ("demo:kuzu-evidence", "demo:daemon-decision", "LED_TO"),
        ("demo:daemon-decision", "demo:bridge-guard", "GUARDED_BY"),
        (
            "demo:dashboard-live-assumption",
            "demo:snapshot-evidence",
            "CHALLENGED_BY",
        ),
        ("demo:snapshot-evidence", "demo:snapshot-decision", "LED_TO"),
        ("demo:snapshot-decision", "demo:loopback-guard", "GUARDED_BY"),
        ("demo:dependency-audit", "demo:runtime-lock", "LED_TO"),
        ("demo:runtime-lock", "demo:sqlite-default", "ENABLES"),
        ("demo:sqlite-default", "demo:data-control", "GUARDED_BY"),
    } <= memory_relationships
    semantic_relationships = [
        edge
        for edge in snapshot["edges"]
        if edge["type"] == "semantic"
    ]
    assert len(semantic_relationships) == 4
    assert all(edge["label"] == "RELATED_TO" for edge in semantic_relationships)


def test_dashboard_graph_uses_real_decision_trails_not_invented_topic_topology():
    repo_root = Path(__file__).resolve().parents[1]
    graph_source = (
        repo_root
        / "src"
        / "dashboard"
        / "ui"
        / "src"
        / "components"
        / "KnowledgeGraph.tsx"
    ).read_text(encoding="utf-8")
    explore_source = (
        repo_root
        / "src"
        / "dashboard"
        / "ui"
        / "src"
        / "components"
        / "ExploreTab.tsx"
    ).read_text(encoding="utf-8")

    assert "Decision graph" in graph_source
    assert "Trace one represented decision." in graph_source
    assert "current truth won" not in graph_source
    assert "CAUSAL_LABELS.has(edge.label)" in graph_source
    assert "Inter-hub edges" not in graph_source
    assert "hub:" not in graph_source
    assert "Topic hub-spoke network" not in explore_source
    assert "Decisions, evidence & safeguards" in explore_source


def test_dashboard_defaults_to_loopback_and_explicit_cors(monkeypatch):
    from src.dashboard import server

    monkeypatch.delenv("ELEFANTE_DASHBOARD_HOST", raising=False)
    monkeypatch.delenv("ELEFANTE_DASHBOARD_CORS_ORIGINS", raising=False)

    assert server._dashboard_host() == "127.0.0.1"
    assert server._dashboard_cors_origins() == [
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ]


def test_dashboard_allows_only_explicit_origin_configuration(monkeypatch):
    from src.dashboard import server

    monkeypatch.setenv(
        "ELEFANTE_DASHBOARD_CORS_ORIGINS",
        "https://dashboard.example.test, https://admin.example.test",
    )

    assert server._dashboard_cors_origins() == [
        "https://dashboard.example.test",
        "https://admin.example.test",
    ]


@pytest.mark.asyncio
async def test_dashboard_requires_capability_for_control_not_origin_alone(
    monkeypatch,
):
    from src.dashboard import server

    monkeypatch.setenv("ELEFANTE_DAEMON_PORT", "9876")
    monkeypatch.setattr(server, "_read_snapshot", lambda: None)

    trusted_request = SimpleNamespace(
        url=SimpleNamespace(scheme="http", hostname="127.0.0.1", port=8000),
    )
    preview_request = SimpleNamespace(
        url=SimpleNamespace(scheme="http", hostname="127.0.0.1", port=8001),
    )

    expected_unavailable = {
        "available": False,
        "mode": "snapshot_only",
        "reason_code": "CONTROL_CAPABILITY_REQUIRED",
        "reason": (
            "Direct Home views are read-only. Open Home through an authenticated "
            "Elefante tool to receive a short-lived control grant."
        ),
    }
    assert await server.get_control_config(trusted_request) == expected_unavailable
    assert await server.get_control_config(preview_request) == {
        "available": False,
        "mode": "snapshot_only",
        "reason_code": "CONTROL_ORIGIN_UNAVAILABLE",
        "reason": "Live controls are intentionally unavailable from this dashboard origin.",
    }
    assert "/api/control-config" in {route.path for route in server.app.routes}


@pytest.mark.asyncio
async def test_showcase_never_advertises_live_control_even_on_home_port(monkeypatch):
    from src.dashboard import server

    monkeypatch.setattr(
        server,
        "_read_snapshot",
        lambda: {
            "curation": {
                "purpose": "Elefante Memory Intelligence dashboard showcase",
                "deterministic": True,
                "contains_user_data": False,
            }
        },
    )
    trusted_request = SimpleNamespace(
        url=SimpleNamespace(scheme="http", hostname="localhost", port=8000),
    )

    assert await server.get_control_config(trusted_request) == {
        "available": False,
        "mode": "snapshot_only",
        "reason_code": "SHOWCASE_SNAPSHOT_READ_ONLY",
        "reason": "Live controls are intentionally unavailable for example data.",
    }


@pytest.mark.asyncio
async def test_graph_exposes_only_bounded_showcase_context(monkeypatch):
    from src.dashboard import server

    monkeypatch.setattr(
        server,
        "_read_snapshot",
        lambda: {
            "generated_at": "2026-08-27T12:00:00+00:00",
            "curation": {
                "purpose": "Elefante Memory Intelligence dashboard showcase",
                "deterministic": True,
                "synthetic_behavioral_metadata": True,
                "source_grounded_content": True,
                "contains_user_data": False,
                "disclaimer": "untrusted arbitrary copy must not cross the API",
            },
            "nodes": [],
            "edges": [],
            "stats": {"total_nodes": 0, "memories": 0, "entities": 0, "edges": 0},
        },
    )

    result = await server.get_graph(limit=10)

    assert result["snapshot_context"] == {
        "mode": "showcase",
        "label": "Example workspace",
        "contains_user_data": False,
        "source_grounded_content": True,
        "synthetic_behavioral_metadata": True,
        "disclaimer": "Deterministic example data; counts and activity do not describe customer behavior or product performance.",
    }
    assert "curation" not in result


def test_dashboard_container_defaults_remain_host_loopback_only():
    repo_root = Path(__file__).resolve().parents[1]
    dockerfile = (repo_root / "Dockerfile").read_text(encoding="utf-8")
    compose = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")

    assert "ELEFANTE_DASHBOARD_HOST=0.0.0.0" not in dockerfile
    assert '"127.0.0.1:8000:8000"' in compose
    assert "ELEFANTE_DASHBOARD_HOST: 0.0.0.0" in compose


@pytest.mark.asyncio
async def test_dashboard_reads_and_searches_only_the_redacted_snapshot(monkeypatch, tmp_path):
    from src.dashboard import server

    snapshot_path = tmp_path / "dashboard_snapshot.json"
    snapshot_path.write_text(
        """{
          "generated_at": "2026-07-22T12:00:00Z",
          "stats": {
            "memories": 1,
            "entities": 0,
            "edges": 0,
            "total_nodes": 1,
            "health": {"counts": {"orphan": 1}},
            "usage": {"total_accesses": 0, "retrieved_memories": 0, "never_retrieved": 1, "retrieval_rate": 0, "average_access_count": 0.0, "max_access_count": 0}
          },
          "nodes": [
            {"id": "memory-1", "type": "memory", "name": "Python style", "description": "Use black for Python formatting", "properties": {"content": "Use black for Python formatting", "title": "Python style", "tags": "python,formatting", "topic": "Code Style", "access_count": 4}},
            {"id": "entity-1", "type": "entity", "name": "Python", "description": "language", "properties": {}}
          ],
          "edges": []
        }""",
        encoding="utf-8",
    )
    monkeypatch.setattr(server, "_snapshot_path", lambda: snapshot_path)
    monkeypatch.setattr(
        server,
        "get_config",
        lambda: SimpleNamespace(elefante=SimpleNamespace(version="test-version")),
    )

    graph = await server.get_graph(limit=10)
    search = await server.search_memories("python formatting", limit=10, min_similarity=1.0)
    stats = await server.get_stats()

    assert {node["id"] for node in graph["nodes"]} == {"memory-1", "entity-1"}
    assert search == {
        "success": True,
        "count": 1,
        "results": [
            {
                "id": "memory-1",
                "content": "Use black for Python formatting",
                "metadata": {
                    "content": "Use black for Python formatting",
                    "title": "Python style",
                    "tags": "python,formatting",
                    "topic": "Code Style",
                    "access_count": 4,
                },
                "similarity": 1.0,
            }
        ],
    }
    assert "data_dir" not in stats["elefante"]
    assert "path" not in stats["snapshot"]
    assert stats["snapshot"]["health"] == {"counts": {"orphan": 1}}
    assert stats["snapshot"]["usage"]["never_retrieved"] == 1


def test_dashboard_has_no_browser_triggered_snapshot_mutation_or_live_store_import():
    from src.dashboard import server

    route_paths = {route.path for route in server.app.routes}
    source = Path(server.__file__).read_text(encoding="utf-8")

    assert "/api/refresh" not in route_paths
    assert "get_vector_store" not in source
    assert "subprocess.run" not in source
    assert "allow_methods=[\"GET\"]" in source


@pytest.mark.parametrize("mutation", ["CREATE", "MERGE", "SET", "DELETE", "DROP", "REMOVE"])
def test_graph_query_validator_rejects_mutations(mutation):
    from src.utils.validators import ValidationError, validate_cypher_query

    with pytest.raises(ValidationError, match="read-only"):
        validate_cypher_query(f"{mutation} (n:Entity)")


def test_graph_query_validator_accepts_read_only_match():
    from src.utils.validators import validate_cypher_query

    assert validate_cypher_query("MATCH (n:Entity) RETURN n LIMIT 10") == "MATCH (n:Entity) RETURN n LIMIT 10"


def test_provenance_backfill_is_dry_run_by_default():
    repo_root = Path(__file__).resolve().parents[1]
    source = (repo_root / "scripts" / "lifecycle" / "backfill_memory_provenance.py").read_text(encoding="utf-8")

    assert 'parser.add_argument("--apply", action="store_true"' in source
    assert 'backfill(apply=args.apply)' in source
    assert '"tool": "legacy"' in source
    assert "REPO_ROOT = Path(__file__).resolve().parents[2]" in source


def test_provenance_backfill_reports_only_missing_graph_links(monkeypatch):
    import scripts.lifecycle.backfill_memory_provenance as migration
    from src.core.graph_store import GraphStore

    source = {
        "tool": "legacy",
        "instance_id": "pre-daemon",
        "session_id": "pre-daemon",
        "transport": "legacy-stdio",
    }
    memory = Memory(
        content="legacy memory",
        metadata=MemoryMetadata(custom_metadata={"elefante_source": source}),
    )
    memory.metadata.memory_type = memory.metadata.memory_type.value
    memory.metadata.status = memory.metadata.status.value

    class VectorStore:
        async def get_all(self, **_kwargs):
            return [memory]

    class Graph:
        def __init__(self):
            self.entities = set()
            self.links = set()

        _source_id = staticmethod(GraphStore._source_id)

        async def execute_query(self, query):
            if "WRITTEN_BY" not in query:
                return [{"memory_id": memory_id} for memory_id in self.entities]
            return [
                {"memory_id": memory_id, "source_id": source_id}
                for memory_id, source_id in self.links
            ]

        async def create_entity(self, entity):
            self.entities.add(str(entity.id))

        async def record_memory_source(self, memory_id, provenance):
            self.links.add((str(memory_id), self._source_id(provenance)))

    graph = Graph()
    monkeypatch.setattr(migration, "get_vector_store", VectorStore)
    monkeypatch.setattr(migration, "get_graph_store", lambda: graph)

    assert asyncio.run(migration.backfill(apply=False)) == (0, 0, 1, 1)
    assert asyncio.run(migration.backfill(apply=True)) == (0, 0, 1, 1)
    assert asyncio.run(migration.backfill(apply=False)) == (0, 0, 0, 0)


def test_get_graph_handles_null_name_safely(monkeypatch):
    from src.dashboard import server

    mock_snapshot = {
        "nodes": [
            {"id": "node-1", "name": None, "type": "memory", "properties": None},
            {"id": "node-2", "name": "Valid Node", "type": "concept", "properties": {}},
        ],
        "edges": [],
        "project_registry": {
            "status": "ready",
            "schema_version": 1,
            "mode": "strict",
            "revision": 2,
            "projects": [
                {
                    "project_id": "project-a",
                    "name": "Alpha",
                    "root": "/company/alpha",
                    "active": True,
                    "created_at": "2026-08-29T12:00:00+00:00",
                    "updated_at": "2026-08-29T12:00:00+00:00",
                }
            ],
        },
        "stats": {"total_nodes": 2},
    }

    monkeypatch.setattr(server, "_read_snapshot", lambda: mock_snapshot)

    result = asyncio.run(server.get_graph(limit=10))
    assert len(result["nodes"]) == 2
    assert result["nodes"][0]["label"] == ""
    assert result["nodes"][0]["name"] == ""
    assert result["nodes"][1]["label"] == "Valid Node"
    assert result["project_registry"]["mode"] == "strict"
    assert result["project_registry"]["projects"][0]["name"] == "Alpha"
