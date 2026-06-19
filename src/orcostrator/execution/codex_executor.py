from __future__ import annotations

import logging
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from orcostrator.execution.exceptions import CodexInvocationError
from orcostrator.execution.workflow_models import WorkflowTask

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CodexExecutionResult:
    returncode: int
    stdout: str
    stderr: str


class CodexRunner(Protocol):
    def run(self, repo_root: Path, task: WorkflowTask) -> CodexExecutionResult: ...


def build_instruction_prompt(task: WorkflowTask, plan_text: str | None = None) -> str:
    from orcostrator.execution.context_builder import build_agent_instruction

    return build_agent_instruction(task, plan_text)


class CodexExecutor:
    def __init__(
        self,
        *,
        codex_bin: str = "codex",
        extra_args: list[str] | None = None,
    ) -> None:
        self._codex_bin = codex_bin
        if extra_args is None:
            self._extra_args = ["--full-auto"]
        else:
            self._extra_args = list(extra_args)

    def run(self, repo_root: Path, task: WorkflowTask) -> CodexExecutionResult:
        if not shutil.which(self._codex_bin):
            raise CodexInvocationError(
                f"Codex CLI not found on PATH ({self._codex_bin!r}). Install the Codex CLI and retry."
            )
        from orcostrator.execution.context_builder import load_plan_text

        repo = repo_root.resolve()
        instruction = build_instruction_prompt(task, load_plan_text(repo))
        cmd = [
            self._codex_bin,
            "exec",
            "-C",
            str(repo),
            *self._extra_args,
            instruction,
        ]
        logger.debug("Running Codex: %s", cmd[:6])
        try:
            proc = subprocess.run(
                cmd,
                cwd=str(repo),
                text=True,
                capture_output=True,
                check=False,
            )
        except OSError as exc:
            raise CodexInvocationError(f"Could not start Codex process: {exc}") from exc
        return CodexExecutionResult(
            returncode=int(proc.returncode),
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
        )
