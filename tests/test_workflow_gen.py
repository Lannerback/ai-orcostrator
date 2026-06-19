from __future__ import annotations

import json
from pathlib import Path

import pytest

from orcostrator.config import OrcostratorConfig
from orcostrator.graphs.workflow_gen import run_workflow_gen_graph
from orcostrator.llm.registry import AgentRegistry, AgentRegistryError, AgentSpec


class FakeTextLLM:
    def __init__(self, replies: list[str]) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self._replies.pop(0)


def _valid_workflow() -> str:
    return json.dumps(
        [
            {
                "task_id": "auth",
                "agent_name": "builder",
                "type": "agent_task",
                "provider": "codex",
                "model": "gpt-5.4",
                "objective": "Implement auth",
                "instructions": "Build the JWT auth module",
                "requirement_ids": ["R1"],
                "plan_refs": ["§6 Architecture"],
                "context": {"paths": ["plans/plan.md", "src/auth/"]},
                "acceptance_criteria": ["login returns JWT"],
                "retry": {"max_attempts": 1},
                "may_require_clarification": False,
                "dependencies": [],
            }
        ]
    )


def test_workflow_gen_parses_and_persists(tmp_path: Path) -> None:
    llm = FakeTextLLM([_valid_workflow()])
    registry = AgentRegistry({})

    state = run_workflow_gen_graph(llm, OrcostratorConfig(), registry, tmp_path, "PLAN")

    out = tmp_path / "plans" / "workflow.json"
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data[0]["task_id"] == "auth"
    assert data[0]["plan_refs"] == ["§6 Architecture"]
    assert state["workflow_path"] == str(out)


def test_workflow_gen_repairs_invalid_json(tmp_path: Path) -> None:
    llm = FakeTextLLM(["not json at all", _valid_workflow()])

    run_workflow_gen_graph(llm, OrcostratorConfig(), AgentRegistry({}), tmp_path, "PLAN")

    assert len(llm.calls) == 2
    assert "failed validation" in llm.calls[1][1]


def test_workflow_gen_rejects_unconfigured_agent(tmp_path: Path) -> None:
    registry = AgentRegistry(
        {"codex": AgentSpec(provider="codex", command=["codex"], models=frozenset({"gpt-other"}))}
    )
    llm = FakeTextLLM([_valid_workflow()])  # targets codex/gpt-5.4, not in registry

    with pytest.raises(AgentRegistryError):
        run_workflow_gen_graph(llm, OrcostratorConfig(), registry, tmp_path, "PLAN")
