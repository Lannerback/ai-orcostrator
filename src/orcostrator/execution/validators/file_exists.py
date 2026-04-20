from __future__ import annotations

from pathlib import Path

from orcostrator.execution.validators.base import TaskOutputValidator, ValidationOutcome


class FileExistsValidator(TaskOutputValidator):
    def __init__(self, paths: list[str]) -> None:
        self._paths = list(paths)

    def validate(self, repo_root: Path) -> ValidationOutcome:
        root = repo_root.resolve()
        missing_files: list[str] = []
        missing_dirs: list[str] = []
        for rel in self._paths:
            candidate = (root / rel).resolve()
            try:
                candidate.relative_to(root)
            except ValueError:
                if rel.endswith("/"):
                    missing_dirs.append(rel)
                else:
                    missing_files.append(rel)
                continue
            if rel.endswith("/"):
                if not candidate.is_dir():
                    missing_dirs.append(rel)
            elif not candidate.is_file():
                missing_files.append(rel)
        if missing_files or missing_dirs:
            parts: list[str] = []
            if missing_files:
                parts.append(f"Missing files: {', '.join(missing_files)}")
            if missing_dirs:
                parts.append(f"Missing directories: {', '.join(missing_dirs)}")
            return ValidationOutcome(ok=False, detail="; ".join(parts))
        return ValidationOutcome(ok=True, detail="All required files/directories exist")
