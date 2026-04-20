from __future__ import annotations

from pathlib import Path

from orcostrator.execution.validators.base import TaskOutputValidator, ValidationOutcome


class FileExistsValidator(TaskOutputValidator):
    def __init__(self, paths: list[str]) -> None:
        self._paths = list(paths)

    def validate(self, repo_root: Path) -> ValidationOutcome:
        root = repo_root.resolve()
        missing: list[str] = []
        for rel in self._paths:
            candidate = (root / rel).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                missing.append(rel)
                continue
            if not candidate.is_file():
                missing.append(rel)
        if missing:
            return ValidationOutcome(ok=False, detail=f"Missing files: {', '.join(missing)}")
        return ValidationOutcome(ok=True, detail="All required files exist")
