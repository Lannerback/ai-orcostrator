from __future__ import annotations

from typing import TypedDict


class WorkflowRunState(TypedDict, total=False):
    repo_root: str
    completed: list[str]
    failed: list[str]
    pending: list[str]
    current_task_id: str | None
    attempts: dict[str, int]
    last_stdout: dict[str, str]
    last_stderr: dict[str, str]
    last_returncode: dict[str, int]
    validation_ok: dict[str, bool]
    validation_detail: dict[str, str]
