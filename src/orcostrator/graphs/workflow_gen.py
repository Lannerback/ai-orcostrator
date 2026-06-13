from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from orcostrator.config import OrcostratorConfig
from orcostrator.llm.ollama import OllamaClient
from orcostrator.sys_prompt import load_sys_prompt
from orcostrator.workflow.schema import (
    WorkflowParseError,
    WorkflowTask,
    parse_workflow_json,
)

WORKFLOW_SYSTEM_PROMPT = load_sys_prompt("workflow_sys_prompt.txt")
logger = logging.getLogger(__name__)


class WorkflowGenState(TypedDict, total=False):
    plan_path: str
    plan_md: str
    raw_llm_output: str
    llm_call_count: int
    validation_errors: str | None
    parse_ok: bool
    workflow_out_path: str
    allowed_task_types: list[str]
    max_attempts: int


def _load_plan(state: WorkflowGenState) -> WorkflowGenState:
    path = Path(state["plan_path"])
    logger.info("Workflow generation: loading plan from %s", path)
    if not path.is_file():
        raise FileNotFoundError(f"Plan file not found: {path}")
    text = path.read_text(encoding="utf-8")
    logger.info("Workflow generation: plan loaded (%s chars)", len(text))
    return {"plan_md": text}


def _make_llm_node(client: OllamaClient):
    def llm_generate(state: WorkflowGenState) -> WorkflowGenState:
        count = int(state.get("llm_call_count", 0)) + 1
        logger.info("Workflow generation: requesting workflow JSON from LLM (attempt %s/3)", count)
        user_parts: list[str] = [
            "Workflow config (source of truth):\n"
            + json.dumps(
                {
                    "allowed_task_types": state.get("allowed_task_types", []),
                    "max_attempts": state.get("max_attempts", 1),
                },
                indent=2,
            ),
            "Approved plan (Markdown):\n\n" + state["plan_md"],
        ]
        prev = state.get("validation_errors")
        if prev:
            user_parts.append("Previous validation errors (fix the JSON to satisfy the schema):\n\n" + prev)
        user = "\n\n".join(user_parts)
        raw = client.chat(WORKFLOW_SYSTEM_PROMPT, user)
        logger.info("Workflow generation: LLM output received (%s chars)", len(raw))
        return {
            "raw_llm_output": raw,
            "llm_call_count": count,
            "validation_errors": None,
            "parse_ok": False,
        }

    return llm_generate


def _validate_and_write(state: WorkflowGenState) -> WorkflowGenState:
    out_path = Path(state["workflow_out_path"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    logger.info("Workflow generation: validating LLM output")
    try:
        tasks: list[WorkflowTask] = parse_workflow_json(state["raw_llm_output"])
    except WorkflowParseError as exc:
        logger.info("Workflow generation: schema validation failed")
        return {
            "parse_ok": False,
            "validation_errors": exc.message,
        }
    allowed = set(state.get("allowed_task_types", []))
    unsupported = sorted({t.type for t in tasks if t.type not in allowed})
    if unsupported:
        logger.info("Workflow generation: unsupported task types found: %s", unsupported)
        return {
            "parse_ok": False,
            "validation_errors": (
                "Workflow contains unsupported task type(s): "
                f"{unsupported}; allowed types from config: {sorted(allowed)}"
            ),
        }
    max_attempts = int(state.get("max_attempts", 1))
    for task in tasks:
        task.retry.max_attempts = min(task.retry.max_attempts, max_attempts)
    payload = [t.model_dump(mode="json") for t in tasks]
    out_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    logger.info("Workflow generation: wrote validated workflow to %s (%s tasks)", out_path, len(tasks))
    return {"parse_ok": True, "validation_errors": None}


def _route_after_validate(
    state: WorkflowGenState,
) -> Literal["retry", "done", "fail"]:
    if state.get("parse_ok"):
        logger.info("Workflow generation: validation passed, finishing")
        return "done"
    if int(state.get("llm_call_count", 0)) < 3:
        logger.info("Workflow generation: retrying generation after validation failure")
        return "retry"
    logger.info("Workflow generation: max attempts reached, failing")
    return "fail"


def _build_workflow_graph(client: OllamaClient) -> StateGraph:
    graph = StateGraph(WorkflowGenState)
    graph.add_node("load_plan", _load_plan)
    graph.add_node("llm_generate", _make_llm_node(client))
    graph.add_node("validate", _validate_and_write)

    graph.add_edge(START, "load_plan")
    graph.add_edge("load_plan", "llm_generate")
    graph.add_edge("llm_generate", "validate")
    graph.add_conditional_edges(
        "validate",
        _route_after_validate,
        {
            "retry": "llm_generate",
            "done": END,
            "fail": END,
        },
    )
    return graph.compile()


def run_workflow_graph(
    client: OllamaClient,
    config: OrcostratorConfig,
    cwd: Path,
    plan_path: Path | None = None,
) -> WorkflowGenState:
    plans = config.plans_directory(cwd)
    plan_file = plan_path if plan_path is not None else (plans / "plan.md")
    workflow_out = plans / "workflow.json"
    initial: WorkflowGenState = {
        "plan_path": str(plan_file.resolve()),
        "workflow_out_path": str(workflow_out.resolve()),
        "llm_call_count": 0,
        "validation_errors": None,
        "parse_ok": False,
        "allowed_task_types": list(config.workflow.allowed_task_types),
        "max_attempts": int(config.workflow.max_attempts),
    }
    logger.info("Workflow generation: starting graph")
    app = _build_workflow_graph(client)
    result = app.invoke(initial)
    logger.info("Workflow generation: graph completed")
    return result
