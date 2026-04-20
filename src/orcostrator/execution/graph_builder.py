from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from orcostrator.execution.codex_executor import CodexRunner
from orcostrator.execution.error_reporter import TaskFailureReportInput, write_task_failure_markdown
from orcostrator.execution.exceptions import PermanentTaskFailure
from orcostrator.execution.retry import run_with_max_attempts
from orcostrator.execution.run_state import WorkflowRunState
from orcostrator.execution.validators import validate_task_outputs
from orcostrator.execution.workflow_models import WorkflowTask
from orcostrator.execution.workflow_validator import topological_task_order

logger = logging.getLogger(__name__)


def _merge_updates(state: WorkflowRunState, **kwargs: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, val in kwargs.items():
        if key in ("last_stdout", "last_stderr", "last_returncode", "validation_ok", "validation_detail"):
            base = dict(state.get(key, {}))
            base.update(val)
            out[key] = base
        elif key == "attempts":
            base = dict(state.get("attempts", {}))
            base.update(val)
            out[key] = base
        else:
            out[key] = val
    return out


def _make_task_node(
    task: WorkflowTask,
    codex: CodexRunner,
    *,
    errors_dir: Path | None,
) -> Any:
    tid = task.task_id

    def run_task(state: WorkflowRunState) -> WorkflowRunState:
        repo = Path(state["repo_root"])
        logger.info("Task started: %s", tid)
        updates: dict[str, Any] = {"current_task_id": tid}

        def attempt_fn(attempt: int) -> tuple[bool, tuple[object, object]]:
            logger.info("Task %s attempt %s/%s", tid, attempt, task.retry.max_attempts)
            codex_result = codex.run(repo, task)
            logger.info(
                "Task %s Codex finished (returncode=%s, stdout_bytes=%s, stderr_bytes=%s)",
                tid,
                codex_result.returncode,
                len(codex_result.stdout.encode("utf-8")),
                len(codex_result.stderr.encode("utf-8")),
            )
            validation = validate_task_outputs(repo, task)
            if validation.ok:
                logger.info("Task %s validation passed", tid)
            else:
                logger.info("Task %s validation failed: %s", tid, validation.detail)
                if attempt < task.retry.max_attempts:
                    logger.info("Retry started for task %s", tid)
            ok = validation.ok
            logger.info("Task %s execution step finished (validation_ok=%s)", tid, ok)
            return ok, (codex_result, validation)

        ok, (last_codex, last_val), attempts_used = run_with_max_attempts(
            task.retry.max_attempts,
            attempt_fn,
        )

        stdout_updates = {tid: last_codex.stdout}
        stderr_updates = {tid: last_codex.stderr}
        rc_updates = {tid: last_codex.returncode}
        val_ok_updates = {tid: last_val.ok}
        val_detail_updates = {tid: last_val.detail}
        attempt_updates = {tid: attempts_used}

        merged = _merge_updates(
            state,
            last_stdout=stdout_updates,
            last_stderr=stderr_updates,
            last_returncode=rc_updates,
            validation_ok=val_ok_updates,
            validation_detail=val_detail_updates,
            attempts=attempt_updates,
        )
        updates.update(merged)

        if ok:
            completed = list(state.get("completed", []))
            completed.append(tid)
            pending = [p for p in state.get("pending", []) if p != tid]
            updates["completed"] = completed
            updates["pending"] = pending
            updates["current_task_id"] = None
            logger.info("Task finished successfully: %s", tid)
            return updates

        failed = list(state.get("failed", []))
        failed.append(tid)
        pending = [p for p in state.get("pending", []) if p != tid]
        updates["failed"] = failed
        updates["pending"] = pending
        updates["current_task_id"] = None

        payload = TaskFailureReportInput(
            task=task,
            attempts_performed=attempts_used,
            codex=last_codex,
            validation=last_val,
            timestamp_utc=datetime.now(timezone.utc),
        )
        write_task_failure_markdown(payload, errors_dir=errors_dir)
        logger.error("Task permanently failed: %s (report written)", tid)
        raise PermanentTaskFailure(f"Task {tid!r} failed after {attempts_used} attempt(s)", task_id=tid)

    return run_task


def build_workflow_execution_graph(
    tasks: list[WorkflowTask],
    *,
    codex: CodexRunner,
    errors_dir: Path | None = None,
) -> CompiledStateGraph[WorkflowRunState, object, WorkflowRunState, WorkflowRunState]:
    order = topological_task_order(tasks)
    graph: StateGraph[WorkflowRunState] = StateGraph(WorkflowRunState)
    if not order:

        def complete(state: WorkflowRunState) -> WorkflowRunState:
            logger.info("Workflow has no tasks; nothing to execute")
            return {}

        graph.add_node("workflow_empty", complete)
        graph.add_edge(START, "workflow_empty")
        graph.add_edge("workflow_empty", END)
        return graph.compile()

    for tid in order:
        task = next(t for t in tasks if t.task_id == tid)
        graph.add_node(tid, _make_task_node(task, codex, errors_dir=errors_dir))

    graph.add_edge(START, order[0])
    for a, b in zip(order, order[1:], strict=False):
        graph.add_edge(a, b)
    graph.add_edge(order[-1], END)
    return graph.compile()


def initial_run_state(repo_root: Path, tasks: list[WorkflowTask]) -> WorkflowRunState:
    order = topological_task_order(tasks)
    return {
        "repo_root": str(repo_root.resolve()),
        "completed": [],
        "failed": [],
        "pending": list(order),
        "current_task_id": None,
        "attempts": {},
        "last_stdout": {},
        "last_stderr": {},
        "last_returncode": {},
        "validation_ok": {},
        "validation_detail": {},
    }
