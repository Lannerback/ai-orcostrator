from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field


class PlanningRefineConfig(BaseModel):
    enabled: bool = Field(default=True)
    mode: Literal["auto", "always", "never"] = Field(default="auto")
    max_attempts: int = Field(default=2, ge=1)


class PlanningConfig(BaseModel):
    granularity: Literal["small", "balanced", "large"] = Field(default="balanced")
    target_task_count: int = Field(default=6, ge=1)
    max_task_count: int = Field(default=12, ge=1)
    refine: PlanningRefineConfig = Field(default_factory=PlanningRefineConfig)


class WorkflowConfig(BaseModel):
    allowed_task_types: list[str] = Field(
        default_factory=lambda: ["agent_task", "shell_task", "file_task", "validation_task"]
    )
    max_attempts: int = Field(default=3, ge=1)


class OrcostratorConfig(BaseModel):
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="qwen2.5:14b")
    requirements_path: str = Field(default="requirements.md")
    plans_dir: str = Field(default="plans")
    planning: PlanningConfig = Field(default_factory=PlanningConfig)
    workflow: WorkflowConfig = Field(default_factory=WorkflowConfig)

    @classmethod
    def load(cls, cwd: Path) -> OrcostratorConfig:
        path = cwd / ".orcostrator" / "config.yaml"
        data: dict[str, Any] = {}
        if path.is_file():
            raw = yaml.safe_load(path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = raw
        return cls.model_validate(data)

    def requirements_file(self, cwd: Path) -> Path:
        return (cwd / self.requirements_path).resolve()

    def plans_directory(self, cwd: Path) -> Path:
        return (cwd / self.plans_dir).resolve()
