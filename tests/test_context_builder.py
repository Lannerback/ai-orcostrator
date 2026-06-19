from __future__ import annotations

from orcostrator.execution.context_builder import build_agent_instruction, extract_global_context
from orcostrator.workflow.schema import TaskContext, WorkflowTask

_PLAN = """# Plan

## 1. Objective
Build a notes API.

## 3. Constraints
No external auth providers.

## 5. Technologies
FastAPI 0.115.

## 6. Architecture & Clean-Code Guidelines
Separate service and DAO.

## 8. Plan
T1 do stuff.
"""


def _agent_task(**overrides: object) -> WorkflowTask:
    base = {
        "task_id": "t1",
        "agent_name": "builder",
        "type": "agent_task",
        "provider": "codex",
        "model": "gpt-5.4",
        "context": TaskContext(paths=["plans/plan.md", "src/"]),
        "may_require_clarification": False,
        "dependencies": [],
    }
    base.update(overrides)
    return WorkflowTask.model_validate(base)


def test_extract_global_context_keeps_only_stable_sections() -> None:
    header = extract_global_context(_PLAN)
    assert "## 1. Objective" in header
    assert "## 3. Constraints" in header
    assert "## 5. Technologies" in header
    assert "## 6. Architecture & Clean-Code Guidelines" in header
    assert "## 8. Plan" not in header


def test_layered_instruction_injects_header_and_criteria_not_full_plan() -> None:
    task = _agent_task(
        objective="Implement auth",
        instructions="Build the JWT module",
        requirement_ids=["R3"],
        plan_refs=["§6 Architecture"],
        acceptance_criteria=["login returns JWT"],
    )
    out = build_agent_instruction(task, _PLAN)

    assert "Implement auth" in out
    assert "Build the JWT module" in out
    assert "login returns JWT" in out
    assert "§6 Architecture" in out
    assert "No external auth providers." in out  # constraint from global header
    assert "## 8. Plan" not in out  # full plan not inlined


def test_include_full_plan_inlines_everything() -> None:
    task = _agent_task(instructions="x", include_full_plan=True)
    out = build_agent_instruction(task, _PLAN)
    assert "## 8. Plan" in out


def test_legacy_prompt_only_task_uses_legacy_format() -> None:
    task = _agent_task(prompt="just do this")
    out = build_agent_instruction(task, _PLAN)
    assert "just do this" in out
    assert "Task context paths" in out
