from __future__ import annotations

from pathlib import Path

from orcostrator.execution.validators.base import TaskOutputValidator, ValidationOutcome
from orcostrator.execution.validators.file_exists import FileExistsValidator
from orcostrator.workflow.schema import WorkflowTask


def validator_for_task(task: WorkflowTask) -> TaskOutputValidator:
    if task.validation is None:
        raise ValueError(f"Task {task.task_id!r} has no validation block")
    if task.validation.type == "file_exists":
        return FileExistsValidator(task.validation.paths)
    raise ValueError(f"Unsupported validation type: {task.validation.type!r}")


def validate_task_outputs(repo_root: Path, task: WorkflowTask) -> ValidationOutcome:
    return validator_for_task(task).validate(repo_root)


__all__ = [
    "FileExistsValidator",
    "TaskOutputValidator",
    "ValidationOutcome",
    "validate_task_outputs",
    "validator_for_task",
]
