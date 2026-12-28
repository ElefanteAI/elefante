"""Small, deterministic governance gates used before task ranking.

Governance answers whether a memory may participate in a task.  It does not
rank memories, synthesize content, or prove that a memory improved an outcome.
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any


class ApplicabilityPolicy(str, Enum):
    """How a recall request decides whether a memory applies.

    ``strict`` keeps the original project/workspace boundary.
    ``meaning`` judges applicability from the memory and the current task;
    project/workspace context is only a ranking clue. Explicit delivery
    policies (``always`` and ``triggered``) remain scoped even in meaning mode
    so a policy from one project cannot force itself into another.
    """

    STRICT = "strict"
    MEANING = "meaning"


def _value(value: Any) -> str:
    return str(getattr(value, "value", value) or "").strip().casefold()


def is_protected(metadata: Any) -> bool:
    """Return whether automation must not archive or weaken this memory."""
    return (
        bool(getattr(metadata, "user_locked", False))
        or _value(getattr(metadata, "retention_policy", "")) == "permanent"
    )


def scope_matches(
    metadata: Any,
    context: str,
    *,
    project: str | None = None,
    workspace: str | None = None,
) -> bool:
    """Check declared and request scope without inventing a default scope."""
    memory_project = str(getattr(metadata, "project", "") or "").strip().casefold()
    memory_workspace = str(getattr(metadata, "workspace", "") or "").strip().casefold()
    if project and memory_project and memory_project != str(project).strip().casefold():
        return False
    if (
        workspace
        and memory_workspace
        and memory_workspace != str(workspace).strip().casefold()
    ):
        return False

    declared = str(getattr(metadata, "scope", "") or "").strip().casefold()
    if not declared or declared == "global":
        return True

    context_folded = str(context or "").casefold()
    candidates = {
        str(project or "").strip().casefold(),
        str(workspace or "").strip().casefold(),
        memory_project,
        memory_workspace,
        context_folded,
    }
    candidates.discard("")
    if declared in candidates:
        return True

    # Permit conventional `project:name` / `workspace:path` declarations while
    # retaining exact matching for arbitrary scope labels.
    if ":" in declared and declared.split(":", 1)[1] in candidates:
        return True
    return bool(
        re.search(
            rf"(?<!\w){re.escape(declared)}(?!\w)",
            context_folded,
        )
    )


def matching_triggers(metadata: Any, context: str) -> list[str]:
    """Return declared literal triggers present in ``context``.

    Triggered delivery is an explicit opt-in path.  Matching remains literal
    and case-insensitive so a host can pass a file name, terminal error, or
    conversation excerpt without introducing a second semantic retriever.
    Duplicate phrases are returned once in declaration order, and the original
    phrase is preserved for a useful explanation in the caller's response.
    """
    triggers = list(getattr(metadata, "trigger", None) or [])
    # ``surfaces_when`` predates the governance field and remains a valid
    # backward-compatible trigger source for memories explicitly marked
    # ``injection_policy=triggered``.
    triggers.extend(list(getattr(metadata, "surfaces_when", None) or []))
    context_folded = str(context or "").casefold()
    if not context_folded:
        return []

    matches: list[str] = []
    seen: set[str] = set()
    for trigger in triggers:
        phrase = str(trigger).strip()
        key = phrase.casefold()
        if not key or key in seen:
            continue
        seen.add(key)
        if key in context_folded:
            matches.append(phrase)
    return matches


def trigger_matches(metadata: Any, context: str) -> bool:
    """Return true when a declared trigger phrase appears in the context."""
    return bool(matching_triggers(metadata, context))


def governance_reason(
    metadata: Any,
    context: str,
    *,
    project: str | None = None,
    workspace: str | None = None,
    applicability: ApplicabilityPolicy | str = ApplicabilityPolicy.STRICT,
) -> str | None:
    """Return a rejection reason, or ``None`` when ranked delivery is allowed.

    ``always`` is intentionally fail-closed unless the user explicitly locked
    the memory.  A locked always-inject memory returns ``None`` so the caller
    can reserve it before ordinary ranking.
    """
    policy = _value(getattr(metadata, "injection_policy", "ranked")) or "ranked"
    mode = _value(applicability) or ApplicabilityPolicy.STRICT.value

    # Ranked evidence is judged by meaning and the current task. The project
    # and workspace remain ranking clues, not admission gates. Opt-in delivery
    # policies stay scoped: another project's "always" or triggered policy must
    # not force itself into this task.
    if mode == ApplicabilityPolicy.MEANING.value and policy == "ranked":
        memory_project = _value(getattr(metadata, "project", ""))
        memory_workspace = _value(getattr(metadata, "workspace", ""))
        declared = _value(getattr(metadata, "scope", ""))
        implicit_project_scope = {
            "",
            "global",
            memory_project,
            memory_workspace,
            f"project:{memory_project}" if memory_project else "",
            f"workspace:{memory_workspace}" if memory_workspace else "",
        }
        if declared in implicit_project_scope:
            return None
        # A custom task/topic scope is an explicit user condition, not merely
        # a project label; keep enforcing it by meaning while ignoring the
        # project/workspace boundary as a clue only.
        if scope_matches(metadata, context, project=None, workspace=None):
            return None
        return "governance-scope"
    if mode != ApplicabilityPolicy.MEANING.value or policy != "ranked":
        scope_context_match = bool(project or workspace)
        memory_project = _value(getattr(metadata, "project", ""))
        memory_workspace = _value(getattr(metadata, "workspace", ""))
        if mode == ApplicabilityPolicy.MEANING.value:
            same_subject = (
                (project and memory_project and memory_project == _value(project))
                or (
                    workspace
                    and memory_workspace
                    and memory_workspace == _value(workspace)
                )
            )
            if (
                memory_project or memory_workspace
            ) and not same_subject:
                return "governance-scope"
            if (memory_project or memory_workspace) and not scope_context_match:
                return "governance-scope"
        if not scope_matches(metadata, context, project=project, workspace=workspace):
            return "governance-scope"

    if policy == "always":
        if not bool(getattr(metadata, "user_locked", False)):
            return "always-requires-user-lock"
        return None
    if policy == "triggered" and not trigger_matches(metadata, context):
        return "trigger-not-matched"
    return None


def is_mandatory(
    metadata: Any,
    context: str,
    *,
    project: str | None = None,
    workspace: str | None = None,
    applicability: ApplicabilityPolicy | str = ApplicabilityPolicy.STRICT,
) -> bool:
    """Return true only for a scoped, user-locked always-inject memory."""
    return (
        _value(getattr(metadata, "injection_policy", "ranked")) == "always"
        and bool(getattr(metadata, "user_locked", False))
        and governance_reason(
            metadata,
            context,
            project=project,
            workspace=workspace,
            applicability=applicability,
        )
        is None
    )
