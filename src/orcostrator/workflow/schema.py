from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, Field, TypeAdapter, ValidationError


class TaskContext(BaseModel):
    paths: list[str]


class TaskOutputs(BaseModel):
    files: list[str]


class TaskValidation(BaseModel):
    type: Literal["file_exists"]
    paths: list[str]


class TaskRetry(BaseModel):
    max_attempts: int = Field(ge=0)


class WorkflowTask(BaseModel):
    task_id: str
    agent_name: str
    type: Literal["codex_task"]
    prompt: str
    context: TaskContext
    outputs: TaskOutputs
    validation: TaskValidation
    retry: TaskRetry
    may_require_clarification: bool
    dependencies: list[str]


class WorkflowParseError(ValueError):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def parse_workflow_json(raw_text: str) -> list[WorkflowTask]:
    from orcostrator.workflow.json_clean import clean_llm_json

    try:
        cleaned = clean_llm_json(raw_text)
    except ValueError as exc:
        raise WorkflowParseError(str(exc)) from exc

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise WorkflowParseError(f"Invalid JSON: {exc}") from exc

    adapter = TypeAdapter(list[WorkflowTask])
    try:
        return adapter.validate_python(data)
    except ValidationError as exc:
        details = json.dumps(exc.errors(), indent=2)
        raise WorkflowParseError(f"Schema validation failed:\n{details}") from exc
