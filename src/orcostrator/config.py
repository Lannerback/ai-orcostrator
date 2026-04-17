from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field


class OrcostratorConfig(BaseModel):
    ollama_base_url: str = Field(default="http://127.0.0.1:11434")
    ollama_model: str = Field(default="qwen2.5:14b")
    requirements_path: str = Field(default="requirements.md")
    plans_dir: str = Field(default="plans")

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
