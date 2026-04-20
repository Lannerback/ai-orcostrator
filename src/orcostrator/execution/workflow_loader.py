from __future__ import annotations

import json
import logging
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from orcostrator.execution.exceptions import WorkflowLoadError
from orcostrator.execution.workflow_models import WorkflowTask

logger = logging.getLogger(__name__)


def load_workflow_tasks(path: Path) -> list[WorkflowTask]:
    logger.info("Workflow load started for %s", path)
    if not path.is_file():
        raise WorkflowLoadError(f"Workflow file not found: {path}")
    raw = path.read_text(encoding="utf-8")
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WorkflowLoadError(f"Invalid JSON: {exc}") from exc
    if not isinstance(data, list):
        raise WorkflowLoadError("Workflow JSON must be a top-level array of tasks")
    adapter = TypeAdapter(list[WorkflowTask])
    try:
        tasks = adapter.validate_python(data)
    except ValidationError as exc:
        details = json.dumps(exc.errors(), indent=2)
        raise WorkflowLoadError(f"Schema validation failed:\n{details}") from exc
    logger.info("Workflow load finished (%s tasks)", len(tasks))
    return tasks
