"""Daemon startup retrieval warmup tests."""

from __future__ import annotations

from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from src.core.project_registry import ProjectRegistryMode
from src.mcp import daemon


class _Registry:
    def __init__(self, projects, mode=ProjectRegistryMode.COMPATIBILITY):
        self._projects = projects
        self.mode = mode

    def list_projects(self, *, include_inactive=True):
        return list(self._projects)


class _Elefante:
    def __init__(self, projects, *, fail=False, mode=ProjectRegistryMode.COMPATIBILITY):
        self.registry = _Registry(projects, mode)
        self.fail = fail
        self.calls = []
        self.active_guards = 0

    def _get_project_registry(self):
        return self.registry

    async def _recall_answer_context(self, question, **kwargs):
        self.calls.append((question, kwargs))
        if self.fail:
            raise RuntimeError("warmup retrieval failed")

    @asynccontextmanager
    async def active_work_guard(self):
        self.active_guards += 1
        try:
            yield
        finally:
            self.active_guards -= 1


@pytest.mark.asyncio
async def test_warmup_runs_one_discarded_read_only_recall_in_first_active_project():
    projects = [
        SimpleNamespace(project_id="inactive", root="/tmp/inactive", active=False),
        SimpleNamespace(project_id="active-a", root="/tmp/active-a", active=True),
        SimpleNamespace(project_id="active-b", root="/tmp/active-b", active=True),
    ]
    server = _Elefante(projects, mode=ProjectRegistryMode.STRICT)

    await daemon.warm_retrieval_stack(server)

    assert server.calls == [
        (
            "local memory retrieval warmup",
            {
                "project": "active-a",
                "workspace": "/tmp/active-a",
                "ensure_baseline": False,
            },
        )
    ]
    assert server.active_guards == 0


@pytest.mark.asyncio
async def test_warmup_uses_unscoped_path_only_when_no_projects_registered():
    no_projects = _Elefante([])
    await daemon.warm_retrieval_stack(no_projects)
    assert no_projects.calls == [
        ("local memory retrieval warmup", {"ensure_baseline": False})
    ]
    assert no_projects.active_guards == 0


@pytest.mark.asyncio
async def test_warmup_fails_closed_when_registry_is_unavailable_or_invalid():
    class NoRegistry(_Elefante):
        def _get_project_registry(self):
            raise RuntimeError("registry unavailable")

    no_registry = NoRegistry([])
    await daemon.warm_retrieval_stack(no_registry)
    assert no_registry.calls == [], "invalid registry must not fall back to unscoped warmup"


@pytest.mark.asyncio
async def test_warmup_fails_closed_in_strict_mode_without_an_active_project():
    inactive = SimpleNamespace(project_id="inactive", root="/tmp/inactive", active=False)
    strict_none = _Elefante([inactive], mode=ProjectRegistryMode.STRICT)
    await daemon.warm_retrieval_stack(strict_none)
    assert strict_none.calls == []

    compat_inactive = _Elefante([inactive], mode=ProjectRegistryMode.COMPATIBILITY)
    await daemon.warm_retrieval_stack(compat_inactive)
    assert compat_inactive.calls == [], "inactive projects must not be warmed unscoped"


@pytest.mark.asyncio
async def test_warmup_failure_never_stops_the_daemon():
    server = _Elefante([], fail=True)
    await daemon.warm_retrieval_stack(server)
    assert len(server.calls) == 1


def test_daemon_main_passes_default_warmup_and_honors_explicit_opt_out(tmp_path, monkeypatch):
    from src.dashboard import server as dashboard_server

    monkeypatch.setenv("ELEFANTE_DAEMON_TOKEN_FILE", str(tmp_path / "daemon.token"))
    monkeypatch.delenv("ELEFANTE_DAEMON_AUTH", raising=False)
    monkeypatch.delenv("ELEFANTE_DAEMON_HOST", raising=False)
    monkeypatch.setattr(dashboard_server, "serve_dashboard_in_thread", lambda *, port: None)
    captured = []
    monkeypatch.setattr(
        daemon,
        "create_app",
        lambda **kwargs: captured.append(kwargs) or object(),
    )
    monkeypatch.setattr(daemon.uvicorn, "run", lambda app, **kwargs: None)

    daemon.main()
    assert captured[-1]["warmup"] is True

    monkeypatch.setenv("ELEFANTE_DAEMON_WARMUP", "0")
    daemon.main()
    assert captured[-1]["warmup"] is False
