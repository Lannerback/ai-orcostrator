from __future__ import annotations

from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from orcostrator.config import OrcostratorConfig
from orcostrator.llm.ollama import OllamaClient
from orcostrator.sys_prompt import load_sys_prompt

PLAN_SYSTEM_PROMPT = load_sys_prompt("plan_sys_prompt.txt")


class PlanState(TypedDict, total=False):
    requirements_path: str
    plans_dir: str
    requirements_text: str
    plan_md: str


def _load_requirements(state: PlanState) -> PlanState:
    path = Path(state["requirements_path"])
    if not path.is_file():
        raise FileNotFoundError(f"Requirements file not found: {path}")
    text = path.read_text(encoding="utf-8")
    return {"requirements_text": text}


def _make_llm_node(client: OllamaClient):
    def llm_write_plan(state: PlanState) -> PlanState:
        user = state["requirements_text"]
        plan_md = client.chat(PLAN_SYSTEM_PROMPT, user)
        return {"plan_md": plan_md}

    return llm_write_plan


def _make_persist_node():
    def persist_plan(state: PlanState) -> PlanState:
        plans_dir = Path(state["plans_dir"])
        plans_dir.mkdir(parents=True, exist_ok=True)
        out = plans_dir / "plan.md"
        out.write_text(state["plan_md"], encoding="utf-8")
        return {}

    return persist_plan


def _build_plan_graph(client: OllamaClient) -> Any:
    graph = StateGraph(PlanState)
    graph.add_node("load_requirements", _load_requirements)
    graph.add_node("llm_write_plan", _make_llm_node(client))
    graph.add_node("persist_plan", _make_persist_node())
    graph.add_edge(START, "load_requirements")
    graph.add_edge("load_requirements", "llm_write_plan")
    graph.add_edge("llm_write_plan", "persist_plan")
    graph.add_edge("persist_plan", END)
    return graph.compile()


def run_plan_graph(
    client: OllamaClient,
    config: OrcostratorConfig,
    cwd: Path,
    requirements_path: Path | None = None,
) -> PlanState:
    req = requirements_path if requirements_path is not None else config.requirements_file(cwd)
    plans_dir = config.plans_directory(cwd)
    initial: PlanState = {
        "requirements_path": str(req.resolve()),
        "plans_dir": str(plans_dir),
    }
    app = _build_plan_graph(client)
    return app.invoke(initial)
