from __future__ import annotations

from pathlib import Path

from orcostrator.config import OrcostratorConfig
from orcostrator.graphs.plan import run_plan_graph, split_plan_and_test


class FakeTextLLM:
    def __init__(self, replies: list[str]) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[str, str]] = []

    def generate(self, system: str, user: str) -> str:
        self.calls.append((system, user))
        return self._replies.pop(0)


def test_split_plan_and_test_separates_on_delimiter() -> None:
    plan, test = split_plan_and_test("PLAN BODY\n===TEST.md===\nTEST BODY")
    assert plan == "PLAN BODY"
    assert test == "TEST BODY"


def test_split_plan_and_test_missing_delimiter_returns_empty_test() -> None:
    plan, test = split_plan_and_test("ONLY A PLAN")
    assert plan == "ONLY A PLAN"
    assert test == ""


def test_plan_graph_writes_plan_and_test(tmp_path: Path) -> None:
    plan_body = "## 1. Objective\nBuild X\n\n## 3. Constraints\nNo Y"
    test_body = "# TEST.md\n- unit: foo"
    llm = FakeTextLLM([f"{plan_body}\n===TEST.md===\n{test_body}"])

    state = run_plan_graph(llm, OrcostratorConfig(), tmp_path, "the requirements doc", "plan the login")

    plan_path = tmp_path / "plans" / "plan.md"
    test_path = tmp_path / "plans" / "TEST.md"
    assert plan_path.read_text(encoding="utf-8") == plan_body
    assert test_path.read_text(encoding="utf-8") == test_body
    assert state["plan_md"] == plan_body


def test_plan_graph_includes_requirements_prompt_and_guidance(tmp_path: Path) -> None:
    (tmp_path / "CLAUDE.md").write_text("NEVER hardcode secrets.", encoding="utf-8")
    llm = FakeTextLLM(["## 1. Objective\nx\n===TEST.md===\ny"])

    run_plan_graph(llm, OrcostratorConfig(), tmp_path, "R1. Support login", "do the thing")

    _, user = llm.calls[0]
    assert "NEVER hardcode secrets." in user
    assert "R1. Support login" in user
    assert "do the thing" in user
