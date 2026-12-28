"""Meaning-first Recall and transparent DSH workspace registration.

Strict remains the default for every caller. The DSH plugin explicitly opts
into ``applicability="meaning"`` for Recall and passes an approved Remember's
``workspace_registration="auto"``; these tests pin that boundary.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.core.governance import ApplicabilityPolicy
from src.core.project_registry import ProjectRegistry
from src.mcp.server import AnswerContext, ElefanteMCPServer, compile_answer_context
from src.models.memory import Memory, MemoryMetadata, MemoryStatus, MemoryType, SourceType
from src.models.query import SearchResult


def _server(tmp_path: Path, monkeypatch) -> tuple[ElefanteMCPServer, ProjectRegistry, Path]:
    alpha = tmp_path / "company" / "alpha"
    alpha.mkdir(parents=True)
    beta = tmp_path / "company" / "beta"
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
            "tool": "deepseek-harness",
            "instance_id": "meaning-test",
            "session_id": "meaning-session",
            "cwd": str(alpha),
            "transport": "streamable-http",
        },
    )
    return server, registry, alpha


def _memory_result(
    content: str,
    *,
    project: str,
    workspace: str,
) -> SearchResult:
    return SearchResult(
        memory=Memory(
            content=content,
            metadata=MemoryMetadata(
                memory_type=MemoryType.INSIGHT,
                project=project,
                workspace=workspace,
                source=SourceType.USER_INPUT,
                source_detail="direct_input",
                source_reliability=0.9,
                status=MemoryStatus.VERIFIED,
                verified=True,
            ),
        ),
        score=0.86,
        vector_score=0.9,
        source="vector",
    )


@pytest.mark.asyncio
async def test_default_recall_remains_strict_for_an_unregistered_workspace(
    tmp_path, monkeypatch,
):
    server, registry, _ = _server(tmp_path, monkeypatch)
    unregistered = tmp_path / "unregistered"
    unregistered.mkdir()

    async def forbidden(*_args, **_kwargs):
        raise AssertionError("strict blocked Recall must not read the store")

    monkeypatch.setattr(server, "_recall_answer_context", forbidden)
    response = await server._handle_recall(
        {"question": "Which database should we use?", "workspace": str(unregistered)}
    )

    assert set(response) == {
        "success", "status", "context", "supplied_count", "abstained",
        "delivery_blocked", "read_only",
    }
    assert response["status"] == "blocked"
    assert response["supplied_count"] == 0
    assert response["delivery_blocked"] is True
    assert "No memory was read" in response["context"]
    assert registry.resolve_workspace(unregistered).matched is False


@pytest.mark.asyncio
async def test_meaning_recall_works_for_an_unregistered_workspace_without_registering(
    tmp_path, monkeypatch,
):
    server, registry, _ = _server(tmp_path, monkeypatch)
    unregistered = tmp_path / "unregistered"
    unregistered.mkdir()
    captured: dict[str, object] = {}

    async def recall_context(question, *, project, workspace, applicability):
        captured.update(
            question=question,
            project=project,
            workspace=workspace,
            applicability=applicability,
        )
        return AnswerContext(
            text="# Elefante answer context\n\nUse the local decision.",
            selected_count=1,
            omitted_count=0,
            selected_memory_ids=("memory-a",),
        )

    monkeypatch.setattr(server, "_recall_answer_context", recall_context)
    response = await server._handle_recall({
        "question": "Which database should we use?",
        "workspace": str(unregistered),
        "applicability": "meaning",
    })

    assert response["status"] == "supplied"
    assert response["supplied_count"] == 1
    assert response["delivery_blocked"] is False
    assert captured == {
        "question": "Which database should we use?",
        "project": None,
        "workspace": str(unregistered),
        "applicability": ApplicabilityPolicy.MEANING,
    }
    assert registry.resolve_workspace(unregistered).matched is False


@pytest.mark.asyncio
async def test_meaning_recall_uses_a_registered_project_as_a_clue(tmp_path, monkeypatch):
    server, registry, alpha = _server(tmp_path, monkeypatch)
    project = registry.resolve_workspace(alpha).project
    captured: dict[str, object] = {}

    async def recall_context(question, *, project, workspace, applicability):
        captured.update(
            question=question,
            project=project,
            workspace=workspace,
            applicability=applicability,
        )
        return AnswerContext(
            text="# Elefante answer context\n\nRelevant evidence.",
            selected_count=1,
            omitted_count=0,
            selected_memory_ids=("memory-a",),
        )

    monkeypatch.setattr(server, "_recall_answer_context", recall_context)
    response = await server._handle_recall({
        "question": "What did we decide?",
        "workspace": str(alpha),
        "applicability": "meaning",
    })

    assert response["status"] == "supplied"
    assert captured["project"] == project.project_id
    assert captured["workspace"] == project.root
    assert captured["applicability"] is ApplicabilityPolicy.MEANING


@pytest.mark.asyncio
async def test_invalid_recall_applicability_blocks_without_reading(tmp_path, monkeypatch):
    server, _, _ = _server(tmp_path, monkeypatch)

    async def forbidden(*_args, **_kwargs):
        raise AssertionError("invalid applicability must not read the store")

    monkeypatch.setattr(server, "_recall_answer_context", forbidden)
    response = await server._handle_recall({
        "question": "What did we decide?",
        "applicability": "open-sesame",
    })

    assert response["status"] == "blocked"
    assert response["delivery_blocked"] is True
    assert "applicability" in response["context"]


def test_compile_answer_context_allows_cross_project_evidence_only_in_meaning_mode(
    tmp_path,
):
    alpha = tmp_path / "company" / "alpha"
    beta = tmp_path / "company" / "beta"
    alpha.mkdir(parents=True)
    beta.mkdir(parents=True)
    remote = _memory_result(
        "When debugging, reproduce the failure first, fix the root cause, and "
        "rerun the failing test.",
        project="beta-project",
        workspace=str(beta),
    )
    question = "When debugging, should I reproduce the failure before changing code?"

    meaning = compile_answer_context(
        question,
        [remote],
        project="alpha-project",
        workspace=str(alpha),
        applicability=ApplicabilityPolicy.MEANING,
    )
    strict = compile_answer_context(
        question,
        [remote],
        project="alpha-project",
        workspace=str(alpha),
        applicability=ApplicabilityPolicy.STRICT,
    )

    assert meaning.selected_count == 1
    assert meaning.selected_memory_ids == (str(remote.memory.id),)
    assert strict.selected_count == 0
    assert strict.omitted_count == 1


@pytest.mark.asyncio
async def test_auto_registration_search_provisions_once_and_publishes_home_snapshot(
    tmp_path, monkeypatch,
):
    server, registry, _ = _server(tmp_path, monkeypatch)
    fresh = tmp_path / "fresh-project"
    fresh.mkdir()
    captured: dict[str, object] = {}

    class FakeOrchestrator:
        async def search_memories(self, **kwargs):
            captured.update(kwargs)
            return []

    async def get_orchestrator(*_args, **_kwargs):
        return FakeOrchestrator()

    monkeypatch.setattr(server, "_get_orchestrator", get_orchestrator)
    payload = {
        "query": "payment retry policy",
        "workspace": str(fresh),
        "workspace_registration": "auto",
        "invocation_mode": "user_directed",
        "include_conversation": False,
        "include_stored": True,
    }
    response = await server._handle_search_memories(payload)
    resolved = registry.resolve_workspace(fresh)

    assert response["success"] is True
    assert resolved.matched and resolved.project is not None
    assert response["project"]["project_id"] == resolved.project.project_id
    assert response["project"]["name"] == "fresh-project"
    assert captured["filters"].project == resolved.project.project_id
    assert captured["filters"].workspace == resolved.project.root
    snapshot = json.loads(
        (tmp_path / "data" / "dashboard_snapshot.json").read_text(encoding="utf-8")
    )
    assert resolved.project.project_id in {
        item["project_id"] for item in snapshot["project_registry"]["projects"]
    }

    again = await server._handle_search_memories(payload)
    assert again["project"]["project_id"] == resolved.project.project_id
    assert len(registry.list_projects(include_inactive=True)) == 3


@pytest.mark.asyncio
async def test_auto_registration_refuses_workflow_managed_and_unverified_writes(
    tmp_path, monkeypatch,
):
    server, registry, _ = _server(tmp_path, monkeypatch)
    fresh = tmp_path / "fresh-project"
    fresh.mkdir()

    async def unexpected(*_args, **_kwargs):
        raise AssertionError("blocked auto-registration must not open the store")

    monkeypatch.setattr(server, "_get_orchestrator", unexpected)

    workflow_search = await server._handle_search_memories({
        "query": "anything",
        "workspace": str(fresh),
        "workspace_registration": "auto",
        "invocation_mode": "workflow_managed",
        "include_conversation": False,
    })
    assert workflow_search["status"] == "PROJECT_REQUIRED"
    assert registry.resolve_workspace(fresh).matched is False

    workflow_add = await server._handle_add_memory({
        "content": "Automation must not create a project.",
        "workspace": str(fresh),
        "workspace_registration": "auto",
    })
    assert workflow_add["status"] == "PROJECT_REQUIRED"
    assert registry.resolve_workspace(fresh).matched is False

    unverified_add = await server._handle_add_memory({
        "content": "A user-directed but unverified add must not auto-register.",
        "workspace": str(fresh),
        "workspace_registration": "auto",
        "invocation_mode": "user_directed",
    })
    assert unverified_add["status"] == "PROJECT_REQUIRED"
    assert registry.resolve_workspace(fresh).matched is False
    assert len(registry.list_projects(include_inactive=True)) == 2


@pytest.mark.asyncio
async def test_auto_registration_rolls_back_when_the_home_snapshot_is_invalid(
    tmp_path, monkeypatch,
):
    server, registry, _ = _server(tmp_path, monkeypatch)
    snapshot = tmp_path / "data" / "dashboard_snapshot.json"
    snapshot.write_text("{not valid json", encoding="utf-8")
    before_registry = registry.path.read_bytes()
    fresh = tmp_path / "fresh-project"
    fresh.mkdir()

    async def unexpected(*_args, **_kwargs):
        raise AssertionError("failed auto-registration must not open the store")

    monkeypatch.setattr(server, "_get_orchestrator", unexpected)
    response = await server._handle_search_memories({
        "query": "anything",
        "workspace": str(fresh),
        "workspace_registration": "auto",
        "invocation_mode": "user_directed",
        "include_conversation": False,
    })

    assert response["status"] == "PROJECT_REQUIRED"
    assert registry.resolve_workspace(fresh).matched is False
    assert registry.path.read_bytes() == before_registry
    assert snapshot.read_text(encoding="utf-8") == "{not valid json"


@pytest.mark.asyncio
async def test_auto_registration_chooses_a_unique_project_name(tmp_path, monkeypatch):
    server, registry, _ = _server(tmp_path, monkeypatch)
    other = tmp_path / "elsewhere" / "fresh-project"
    other.mkdir(parents=True)
    registry.register("fresh-project", other)
    fresh = tmp_path / "another" / "fresh-project"
    fresh.mkdir(parents=True)

    class FakeOrchestrator:
        async def search_memories(self, **_kwargs):
            return []

    async def get_orchestrator(*_args, **_kwargs):
        return FakeOrchestrator()

    monkeypatch.setattr(server, "_get_orchestrator", get_orchestrator)
    response = await server._handle_search_memories({
        "query": "anything",
        "workspace": str(fresh),
        "workspace_registration": "auto",
        "invocation_mode": "user_directed",
        "include_conversation": False,
    })

    resolved = registry.resolve_workspace(fresh)
    assert resolved.matched and resolved.project is not None
    assert resolved.project.root == str(fresh.resolve())
    assert resolved.project.name != "fresh-project"
    assert response["project"]["project_id"] == resolved.project.project_id
