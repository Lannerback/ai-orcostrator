from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from orcostrator.config import OrcostratorConfig
from orcostrator.llm.provider import TextLLM
from orcostrator.llm.registry import AgentRegistry
from orcostrator.system_prompts import load_system_prompt
from orcostrator.workflow.schema import WorkflowParseError, WorkflowTask, parse_workflow_json

logger = logging.getLogger(__name__)

WORKFLOW_SYSTEM_PROMPT = load_system_prompt("workflow_gen.md")


class WorkflowGenState(TypedDict, total=False):
    plan_md: str
    plans_dir: str
    agents_summary: str
    default_provider: str
    default_agent_model: str
    max_attempts: int
    workflow_json: str
    workflow_path: str


def _build_user_message(state: WorkflowGenState) -> str:
    return (
        "Configured execution agents (provider: models):\n"
        f"{state['agents_summary']}\n\n"
        f"Default provider: {state['default_provider']}\n"
        f"Default model: {state['default_agent_model']}\n"
        f"retry.max_attempts ceiling: {state['max_attempts']}\n\n"
        "Approved implementation plan (source of truth):\n\n"
        f"{state['plan_md']}\n"
    )


def _validate_agents(tasks: list[WorkflowTask], registry: AgentRegistry) -> None:
    """Reject workflows targeting providers/models the user has not configured."""
    if not registry.providers():
        return
    for task in tasks:
        if task.type in {"agent_task", "codex_task"} and task.provider and task.model:
            registry.validate(task.provider, task.model)


def _make_generate_node(llm: TextLLM, registry: AgentRegistry, *, max_repair: int = 1):
    def generate_workflow(state: WorkflowGenState) -> WorkflowGenState:
        user = _build_user_message(state)
        logger.info("Workflow gen: requesting workflow JSON from LLM")
        raw = llm.generate(WORKFLOW_SYSTEM_PROMPT, user)
        last_error: WorkflowParseError | None = None
        for attempt in range(max_repair + 1):
            try:
                tasks = parse_workflow_json(raw)
            except WorkflowParseError as exc:
                last_error = exc
                if attempt == max_repair:
                    break
                logger.info("Workflow gen: invalid JSON, requesting repair (attempt %s)", attempt + 1)
                raw = llm.generate(
                    WORKFLOW_SYSTEM_PROMPT,
                    user
                    + "\n\nYour previous output failed validation with:\n"
                    + str(exc)
                    + "\n\nReturn ONLY the corrected JSON array.",
                )
                continue
            _validate_agents(tasks, registry)
            canonical = json.dumps([t.model_dump(exclude_none=True) for t in tasks], indent=2)
            logger.info("Workflow gen: parsed %s task(s)", len(tasks))
            return {"workflow_json": canonical}
        raise WorkflowParseError(f"Workflow generation failed after repair: {last_error}")

    return generate_workflow


def _persist_workflow(state: WorkflowGenState) -> WorkflowGenState:
    plans_dir = Path(state["plans_dir"])
    plans_dir.mkdir(parents=True, exist_ok=True)
    out = plans_dir / "workflow.json"
    out.write_text(state["workflow_json"], encoding="utf-8")
    logger.info("Workflow gen: wrote workflow to %s", out)
    return {"workflow_path": str(out)}


def _build_graph(llm: TextLLM, registry: AgentRegistry) -> Any:
    graph = StateGraph(WorkflowGenState)
    graph.add_node("generate_workflow", _make_generate_node(llm, registry))
    graph.add_node("persist_workflow", _persist_workflow)
    graph.add_edge(START, "generate_workflow")
    graph.add_edge("generate_workflow", "persist_workflow")
    graph.add_edge("persist_workflow", END)
    return graph.compile()


def run_workflow_gen_graph(
    llm: TextLLM,
    config: OrcostratorConfig,
    registry: AgentRegistry,
    cwd: Path,
    plan_md: str,
) -> WorkflowGenState:
    initial: WorkflowGenState = {
        "plan_md": plan_md,
        "plans_dir": str(config.plans_directory(cwd)),
        "agents_summary": registry.describe_for_prompt(),
        "default_provider": config.workflow.default_provider,
        "default_agent_model": config.workflow.default_agent_model,
        "max_attempts": config.workflow.max_attempts,
    }
    logger.info("Workflow gen: starting graph")
    result = _build_graph(llm, registry).invoke(initial)
    logger.info("Workflow gen: graph completed")
    return result


__all__ = ["WorkflowGenState", "run_workflow_gen_graph", "WorkflowTask"]
