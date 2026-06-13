from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Literal, TypedDict

from langgraph.graph import END, START, StateGraph

from orcostrator.config import OrcostratorConfig
from orcostrator.llm.ollama import OllamaClient
from orcostrator.planning import OversplittingResult, should_refine_plan
from orcostrator.planning.plan_postprocess import enforce_plan_quality
from orcostrator.sys_prompt import load_sys_prompt

PLAN_SYSTEM_PROMPT = load_sys_prompt("plan_sys_prompt.txt")
PLAN_REFINE_SYSTEM_PROMPT = load_sys_prompt("plan_refine_sys_prompt.txt")
logger = logging.getLogger(__name__)


class PlanState(TypedDict, total=False):
    requirements_path: str
    plans_dir: str
    requirements_text: str
    draft_plan_md: str
    plan_md: str
    allowed_task_types: list[str]
    max_attempts: int
    planning_granularity: str
    planning_target_task_count: int
    planning_max_task_count: int
    planning_refine_enabled: bool
    planning_refine_mode: str
    planning_refine_max_attempts: int
    oversplitting_reasons: list[str]
    oversplitting_metrics: dict[str, object]
    refine_call_count: int
    refine_validation_errors: str | None
    refine_used: bool


def _load_requirements(state: PlanState) -> PlanState:
    path = Path(state["requirements_path"])
    logger.info("Planning: loading requirements from %s", path)
    if not path.is_file():
        raise FileNotFoundError(f"Requirements file not found: {path}")
    text = path.read_text(encoding="utf-8")
    logger.info("Planning: requirements loaded (%s chars)", len(text))
    return {"requirements_text": text}


def _make_llm_node(client: OllamaClient):
    def llm_write_draft_plan(state: PlanState) -> PlanState:
        logger.info("Planning: requesting draft plan from LLM")
        user = (
            "Workflow config (source of truth):\n"
            f"- allowed_task_types: {state.get('allowed_task_types', [])}\n"
            f"- max_attempts: {state.get('max_attempts', 1)}\n\n"
            "Planning config (source of truth):\n"
            f"- granularity: {state.get('planning_granularity')}\n"
            f"- target_task_count: {state.get('planning_target_task_count')}\n"
            f"- max_task_count: {state.get('planning_max_task_count')}\n"
            f"- refine: enabled={state.get('planning_refine_enabled')} "
            f"mode={state.get('planning_refine_mode')} "
            f"max_attempts={state.get('planning_refine_max_attempts')}\n\n"
            "Project requirements:\n\n"
            + state["requirements_text"]
        )
        draft = client.chat(PLAN_SYSTEM_PROMPT, user)
        logger.info("Planning: draft plan generated (%s chars)", len(draft))
        return {"draft_plan_md": draft}

    return llm_write_draft_plan


def _make_persist_node():
    def persist_plan(state: PlanState) -> PlanState:
        plans_dir = Path(state["plans_dir"])
        plans_dir.mkdir(parents=True, exist_ok=True)
        out = plans_dir / "plan.md"
        out.write_text(state["plan_md"], encoding="utf-8")
        logger.info("Planning: wrote plan to %s", out)
        return {}

    return persist_plan


def _validate_plan_markdown(plan_md: str) -> list[str]:
    required = [
        "## Project Goal and Scope",
        "## Assumptions and Constraints",
        "## Detailed Task Breakdown",
        "## File and Architecture Definition",
        "## Dependencies Between Tasks",
        "## Validation Strategy",
        "## Risks and Open Questions",
    ]
    missing = [h for h in required if h not in plan_md]
    errors: list[str] = []
    if missing:
        errors.append("Missing required section headings: " + ", ".join(missing))
    if not any(line.lstrip().startswith("1.") for line in plan_md.splitlines()):
        errors.append("No numbered tasks detected (expected '1. **Task**' style).")
    return errors


def _decide_refine(state: PlanState) -> PlanState:
    draft = state.get("draft_plan_md") or ""
    max_task_count = int(state.get("planning_max_task_count", 12))
    res: OversplittingResult = should_refine_plan(draft, max_task_count=max_task_count)
    metrics = {
        "total_tasks": res.metrics.total_tasks,
        "consecutive_same_impacts": res.metrics.consecutive_same_impacts,
        "file_references": res.metrics.file_references,
    }
    logger.info(
        "Planning: refine analysis complete (reasons=%s, total_tasks=%s)",
        len(res.reasons),
        metrics["total_tasks"],
    )
    return {
        "oversplitting_reasons": res.reasons,
        "oversplitting_metrics": metrics,
        "refine_call_count": 0,
        "refine_validation_errors": None,
        "refine_used": False,
    }


def _make_refine_node(client: OllamaClient):
    def llm_refine_plan(state: PlanState) -> PlanState:
        count = int(state.get("refine_call_count", 0)) + 1
        logger.info("Planning: requesting refined plan from LLM (attempt %s)", count)
        draft = state.get("draft_plan_md") or ""
        reasons = state.get("oversplitting_reasons") or []
        metrics = state.get("oversplitting_metrics") or {}
        prev_err = state.get("refine_validation_errors")
        user_parts = [
            "Workflow config (source of truth):\n"
            f"- allowed_task_types: {state.get('allowed_task_types', [])}\n"
            f"- max_attempts: {state.get('max_attempts', 1)}\n\n"
            "Planning config (source of truth):\n"
            f"- granularity: {state.get('planning_granularity')}\n"
            f"- target_task_count: {state.get('planning_target_task_count')}\n"
            f"- max_task_count: {state.get('planning_max_task_count')}\n\n"
            "Oversplitting analysis (merge redundant tasks, especially repeated file touches):\n"
            + f"- reasons: {reasons}\n"
            + f"- metrics: {metrics}\n\n"
            "Project requirements:\n\n"
            + (state.get("requirements_text") or ""),
            "Draft plan (Markdown):\n\n" + draft,
        ]
        if prev_err:
            user_parts.append("Validation errors to fix in the rewritten plan:\n\n" + prev_err)
        user = "\n\n".join(user_parts)
        refined = client.chat(PLAN_REFINE_SYSTEM_PROMPT, user)
        logger.info("Planning: refined plan generated (%s chars)", len(refined))
        return {
            "plan_md": refined,
            "refine_call_count": count,
            "refine_used": True,
        }

    return llm_refine_plan


def _validate_refined_or_fallback(state: PlanState) -> PlanState:
    candidate = state.get("plan_md") or ""
    errs = _validate_plan_markdown(candidate)
    # Treat oversplitting as a fixable quality error during refinement. This gives the
    # refiner LLM a chance to merge tasks before deterministic post-processing runs.
    max_task_count = int(state.get("planning_max_task_count", 12))
    os_res = should_refine_plan(candidate, max_task_count=max_task_count)
    if os_res.reasons:
        errs.append("Plan quality issue: oversplitting detected (" + "; ".join(os_res.reasons) + ")")
    if not errs:
        logger.info("Planning: refined plan validation passed")
        return {"refine_validation_errors": None}
    logger.info("Planning: refined plan validation failed (%s errors)", len(errs))
    return {"refine_validation_errors": "\n".join(f"- {e}" for e in errs)}


def _route_after_decide(state: PlanState) -> Literal["refine", "skip"]:
    enabled = bool(state.get("planning_refine_enabled", True))
    mode = str(state.get("planning_refine_mode", "auto"))
    reasons = state.get("oversplitting_reasons") or []
    if not enabled or mode == "never":
        return "skip"
    if mode == "always":
        return "refine"
    return "refine" if reasons else "skip"


def _route_after_refine_validate(state: PlanState) -> Literal["retry", "fallback", "done"]:
    if not state.get("refine_validation_errors"):
        return "done"
    max_attempts = int(state.get("planning_refine_max_attempts", 2))
    if int(state.get("refine_call_count", 0)) < max_attempts:
        return "retry"
    return "fallback"


def _use_draft_plan(state: PlanState) -> PlanState:
    return {"plan_md": state.get("draft_plan_md") or "", "refine_used": False}


def _enforce_quality(state: PlanState) -> PlanState:
    plan = state.get("plan_md") or ""
    enabled = bool(state.get("planning_refine_enabled", True))
    mode = str(state.get("planning_refine_mode", "auto"))
    max_task_count = int(state.get("planning_max_task_count", 12))
    os_res = should_refine_plan(plan, max_task_count=max_task_count)
    # If refinement is disabled entirely, do not mutate the plan; otherwise apply the
    # deterministic merge when oversplitting is detected.
    if enabled and mode != "never" and os_res.reasons:
        logger.info("Planning: applying deterministic plan quality enforcement")
        plan = enforce_plan_quality(plan)
    else:
        logger.info("Planning: deterministic quality enforcement skipped")
    return {"plan_md": plan}


def _build_plan_graph(client: OllamaClient) -> Any:
    graph = StateGraph(PlanState)
    graph.add_node("load_requirements", _load_requirements)
    graph.add_node("llm_write_draft_plan", _make_llm_node(client))
    graph.add_node("decide_refine", _decide_refine)
    graph.add_node("use_draft", _use_draft_plan)
    graph.add_node("llm_refine_plan", _make_refine_node(client))
    graph.add_node("validate_refine", _validate_refined_or_fallback)
    graph.add_node("enforce_quality", _enforce_quality)
    graph.add_node("persist_plan", _make_persist_node())
    graph.add_edge(START, "load_requirements")
    graph.add_edge("load_requirements", "llm_write_draft_plan")
    graph.add_edge("llm_write_draft_plan", "decide_refine")
    graph.add_conditional_edges(
        "decide_refine",
        _route_after_decide,
        {"refine": "llm_refine_plan", "skip": "use_draft"},
    )
    graph.add_edge("use_draft", "enforce_quality")
    graph.add_edge("llm_refine_plan", "validate_refine")
    graph.add_conditional_edges(
        "validate_refine",
        _route_after_refine_validate,
        {"retry": "llm_refine_plan", "fallback": "use_draft", "done": "enforce_quality"},
    )
    graph.add_edge("enforce_quality", "persist_plan")
    graph.add_edge("persist_plan", END)
    return graph.compile()


def run_plan_graph(
    client: OllamaClient,
    config: OrcostratorConfig,
    cwd: Path,
    requirements_path: Path | None = None,
    *,
    planning_granularity: str | None = None,
    planning_refine_mode: str | None = None,
) -> PlanState:
    req = requirements_path if requirements_path is not None else config.requirements_file(cwd)
    plans_dir = config.plans_directory(cwd)
    gran = planning_granularity or config.planning.granularity
    refine_mode = planning_refine_mode or config.planning.refine.mode
    initial: PlanState = {
        "requirements_path": str(req.resolve()),
        "plans_dir": str(plans_dir),
        "allowed_task_types": list(config.workflow.allowed_task_types),
        "max_attempts": int(config.workflow.max_attempts),
        "planning_granularity": str(gran),
        "planning_target_task_count": int(config.planning.target_task_count),
        "planning_max_task_count": int(config.planning.max_task_count),
        "planning_refine_enabled": bool(config.planning.refine.enabled),
        "planning_refine_mode": str(refine_mode),
        "planning_refine_max_attempts": int(config.planning.refine.max_attempts),
    }
    logger.info(
        "Planning: starting graph (granularity=%s, refine_mode=%s, refine_enabled=%s)",
        initial["planning_granularity"],
        initial["planning_refine_mode"],
        initial["planning_refine_enabled"],
    )
    app = _build_plan_graph(client)
    result = app.invoke(initial)
    logger.info("Planning: graph completed")
    return result
