from __future__ import annotations

import logging
from pathlib import Path

from langgraph.graph.state import CompiledStateGraph

from orcostrator.execution.codex_executor import CodexExecutor, CodexRunner
from orcostrator.execution.graph_builder import build_workflow_execution_graph, initial_run_state
from orcostrator.execution.run_state import WorkflowRunState
from orcostrator.execution.workflow_loader import load_workflow_tasks
from orcostrator.execution.workflow_validator import validate_workflow_graph

logger = logging.getLogger(__name__)


def run_workflow_execution(
    workflow_path: Path,
    repo_root: Path,
    *,
    codex: CodexRunner | None = None,
    codex_exec_extra_args: list[str] | None = None,
    errors_dir: Path | None = None,
) -> WorkflowRunState:
    tasks = load_workflow_tasks(workflow_path)
    validate_workflow_graph(tasks)
    logger.info("Workflow validation passed (%s tasks)", len(tasks))
    if codex is not None:
        runner = codex
    else:
        runner = CodexExecutor(extra_args=codex_exec_extra_args)
    app: CompiledStateGraph[WorkflowRunState, object, WorkflowRunState, WorkflowRunState] = (
        build_workflow_execution_graph(tasks, codex=runner, errors_dir=errors_dir)
    )
    initial = initial_run_state(repo_root, tasks)
    return app.invoke(initial)
