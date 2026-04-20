from __future__ import annotations

import logging
from collections import Counter, deque

from orcostrator.execution.exceptions import WorkflowGraphValidationError
from orcostrator.execution.workflow_models import WorkflowTask

logger = logging.getLogger(__name__)

SUPPORTED_VALIDATION_TYPES = frozenset({"file_exists"})


def validate_workflow_graph(
    tasks: list[WorkflowTask],
    *,
    allowed_task_types: set[str],
) -> None:
    ids = [t.task_id for t in tasks]
    dupes = [tid for tid, c in Counter(ids).items() if c > 1]
    if dupes:
        raise WorkflowGraphValidationError(f"Duplicate task_id values: {sorted(dupes)}")

    task_ids = frozenset(ids)

    for t in tasks:
        if t.type not in allowed_task_types:
            raise WorkflowGraphValidationError(
                f"Unsupported task type {t.type!r} for task {t.task_id!r}; supported: {sorted(allowed_task_types)}"
            )
        if t.validation and t.validation.type not in SUPPORTED_VALIDATION_TYPES:
            raise WorkflowGraphValidationError(
                f"Unsupported validation.type {t.validation.type!r} for task {t.task_id!r}; "
                f"supported: {sorted(SUPPORTED_VALIDATION_TYPES)}"
            )
        for dep in t.dependencies:
            if dep not in task_ids:
                raise WorkflowGraphValidationError(
                    f"Task {t.task_id!r} depends on unknown task_id {dep!r}"
                )
            if dep == t.task_id:
                raise WorkflowGraphValidationError(f"Task {t.task_id!r} must not depend on itself")

    _assert_acyclic(tasks)
    logger.info("Workflow graph validation passed (%s tasks)", len(tasks))


def topological_task_order(tasks: list[WorkflowTask]) -> list[str]:
    # Ordering is independent from config-based task type checks.
    _assert_acyclic(tasks)
    in_degree: dict[str, int] = {t.task_id: len(t.dependencies) for t in tasks}
    adj: dict[str, list[str]] = {t.task_id: [] for t in tasks}
    for t in tasks:
        for dep in t.dependencies:
            adj[dep].append(t.task_id)

    queue = deque(sorted(tid for tid, deg in in_degree.items() if deg == 0))
    order: list[str] = []
    while queue:
        u = queue.popleft()
        order.append(u)
        for v in sorted(adj[u]):
            in_degree[v] -= 1
            if in_degree[v] == 0:
                queue.append(v)

    if len(order) != len(tasks):
        raise WorkflowGraphValidationError("Workflow contains a circular dependency between tasks")
    return order


def _assert_acyclic(tasks: list[WorkflowTask]) -> None:
    task_ids = {t.task_id for t in tasks}
    for t in tasks:
        for dep in t.dependencies:
            if dep not in task_ids:
                raise WorkflowGraphValidationError(
                    f"Task {t.task_id!r} depends on unknown task_id {dep!r}"
                )
            if dep == t.task_id:
                raise WorkflowGraphValidationError(f"Task {t.task_id!r} must not depend on itself")
    in_degree: dict[str, int] = {t.task_id: len(t.dependencies) for t in tasks}
    adj: dict[str, list[str]] = {t.task_id: [] for t in tasks}
    for t in tasks:
        for dep in t.dependencies:
            adj[dep].append(t.task_id)

    queue = deque(tid for tid, deg in in_degree.items() if deg == 0)
    seen = 0
    while queue:
        u = queue.popleft()
        seen += 1
        for v in adj[u]:
            in_degree[v] -= 1
            if in_degree[v] == 0:
                queue.append(v)
    if seen != len(tasks):
        raise WorkflowGraphValidationError("Workflow contains a circular dependency between tasks")
