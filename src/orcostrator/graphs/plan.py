from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from orcostrator.config import OrcostratorConfig
from orcostrator.llm.provider import TextLLM
from orcostrator.system_prompts import load_system_prompt

logger = logging.getLogger(__name__)

PLANNER_SYSTEM_PROMPT = load_system_prompt("planner.md")
_TEST_DELIMITER = "===TEST.md==="
_GUIDANCE_FILES = ("CLAUDE.md", "AGENTS.md")


class PlanState(TypedDict, total=False):
    requirements: str
    user_prompt: str
    repo_root: str
    plans_dir: str
    guidance: str
    plan_md: str
    test_md: str
    plan_path: str
    test_path: str


def split_plan_and_test(text: str) -> tuple[str, str]:
    """Split the planner output into (plan.md, TEST.md) on the agreed delimiter line."""
    if _TEST_DELIMITER in text:
        plan_part, test_part = text.split(_TEST_DELIMITER, 1)
        return plan_part.strip(), test_part.strip()
    logger.warning("Planner output missing %s delimiter; TEST.md will be empty", _TEST_DELIMITER)
    return text.strip(), ""


def _read_guidance(repo_root: Path) -> str:
    chunks: list[str] = []
    for name in _GUIDANCE_FILES:
        path = repo_root / name
        if path.is_file():
            chunks.append(f"### {name}\n\n{path.read_text(encoding='utf-8').strip()}")
    return "\n\n".join(chunks).strip()


def _load_inputs(state: PlanState) -> PlanState:
    guidance = _read_guidance(Path(state["repo_root"]))
    logger.info("Plan: loaded repository guidance (%s chars)", len(guidance))
    return {"guidance": guidance}


def _make_generate_node(llm: TextLLM):
    def generate_plan(state: PlanState) -> PlanState:
        guidance = state.get("guidance") or "(no CLAUDE.md / AGENTS.md found)"
        user = (
            "Requirements document (source of truth):\n\n"
            f"{state['requirements']}\n\n"
            "User request for this planning iteration:\n\n"
            f"{state['user_prompt']}\n\n"
            "Repository guidance to honor:\n\n"
            f"{guidance}\n"
        )
        logger.info("Plan: requesting structured plan from LLM")
        raw = llm.generate(PLANNER_SYSTEM_PROMPT, user)
        plan_md, test_md = split_plan_and_test(raw)
        logger.info("Plan: generated plan (%s chars) and TEST.md (%s chars)", len(plan_md), len(test_md))
        return {"plan_md": plan_md, "test_md": test_md}

    return generate_plan


def _persist_plan(state: PlanState) -> PlanState:
    plans_dir = Path(state["plans_dir"])
    plans_dir.mkdir(parents=True, exist_ok=True)
    plan_path = plans_dir / "plan.md"
    plan_path.write_text(state["plan_md"], encoding="utf-8")
    updates: PlanState = {"plan_path": str(plan_path)}
    test_md = state.get("test_md") or ""
    if test_md:
        test_path = plans_dir / "TEST.md"
        test_path.write_text(test_md, encoding="utf-8")
        updates["test_path"] = str(test_path)
    logger.info("Plan: wrote plan to %s", plan_path)
    return updates


def _build_graph(llm: TextLLM) -> Any:
    graph = StateGraph(PlanState)
    graph.add_node("load_inputs", _load_inputs)
    graph.add_node("generate_plan", _make_generate_node(llm))
    graph.add_node("persist_plan", _persist_plan)
    graph.add_edge(START, "load_inputs")
    graph.add_edge("load_inputs", "generate_plan")
    graph.add_edge("generate_plan", "persist_plan")
    graph.add_edge("persist_plan", END)
    return graph.compile()


def run_plan_graph(
    llm: TextLLM,
    config: OrcostratorConfig,
    cwd: Path,
    requirements: str,
    user_prompt: str,
) -> PlanState:
    initial: PlanState = {
        "requirements": requirements,
        "user_prompt": user_prompt,
        "repo_root": str(cwd.resolve()),
        "plans_dir": str(config.plans_directory(cwd)),
    }
    logger.info("Plan: starting graph")
    result = _build_graph(llm).invoke(initial)
    logger.info("Plan: graph completed")
    return result
