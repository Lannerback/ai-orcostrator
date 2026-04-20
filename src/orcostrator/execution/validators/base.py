from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class ValidationOutcome:
    ok: bool
    detail: str


class TaskOutputValidator:
    def validate(self, repo_root: Path) -> ValidationOutcome:
        raise NotImplementedError
