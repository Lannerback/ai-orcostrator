from __future__ import annotations

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, model_validator


class TaskContext(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paths: list[str]


class TaskOutputs(BaseModel):
    model_config = ConfigDict(extra="forbid")
    files: list[str]


class TaskValidation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    type: Literal["file_exists"]
    paths: list[str]


class TaskRetry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    max_attempts: int = Field(ge=1)


class WorkflowTask(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    agent_name: str
    type: Literal["agent_task", "codex_task", "shell_task", "file_task", "validation_task"]

    prompt: str | None = None
    provider: str | None = None
    model: str | None = None
    command: list[str] | None = None
    operation: Literal["create_directories", "create_file"] | None = None
    targets: list[str] | None = None

    # Raised-altitude agent fields: carry intent + curated plan context instead of micro-ops.
    objective: str | None = None
    instructions: str | None = None
    requirement_ids: list[str] = Field(default_factory=list)
    plan_refs: list[str] = Field(default_factory=list)
    include_full_plan: bool = False
    acceptance_criteria: list[str] = Field(default_factory=list)

    context: TaskContext | None = None
    outputs: TaskOutputs | None = None
    validation: TaskValidation | None = None
    retry: TaskRetry = Field(default_factory=lambda: TaskRetry(max_attempts=1))
    may_require_clarification: bool
    dependencies: list[str]

    @model_validator(mode="after")
    def _validate_by_type(self) -> WorkflowTask:
        if self.type in {"agent_task", "codex_task"}:
            if not (self.prompt or self.instructions):
                raise ValueError("agent_task requires 'prompt' or 'instructions'")
            if not self.provider:
                raise ValueError("agent_task requires 'provider'")
            if not self.model:
                raise ValueError("agent_task requires 'model'")
            if self.context is None:
                raise ValueError("agent_task requires 'context'")
        elif self.type == "shell_task":
            if not self.command:
                raise ValueError("shell_task requires non-empty 'command'")
            if self.provider is not None or self.model is not None:
                raise ValueError("shell_task must not define 'provider' or 'model'")
        elif self.type == "file_task":
            if self.operation is None:
                raise ValueError("file_task requires 'operation'")
            if not self.targets:
                raise ValueError("file_task requires non-empty 'targets'")
            if self.provider is not None or self.model is not None:
                raise ValueError("file_task must not define 'provider' or 'model'")
        elif self.type == "validation_task":
            if self.validation is None:
                raise ValueError("validation_task requires 'validation'")
            if self.provider is not None or self.model is not None:
                raise ValueError("validation_task must not define 'provider' or 'model'")
        return self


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
        details = json.dumps(exc.errors(), indent=2, default=str)
        raise WorkflowParseError(f"Schema validation failed:\n{details}") from exc
