from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from orcostrator.execution.codex_executor import CodexExecutionResult
from orcostrator.execution.validators.base import ValidationOutcome
from orcostrator.execution.workflow_models import WorkflowTask

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class TaskFailureReportInput:
    task: WorkflowTask
    attempts_performed: int
    codex: CodexExecutionResult
    validation: ValidationOutcome
    timestamp_utc: datetime


def default_execution_errors_dir() -> Path:
    return Path.home() / ".orcostrator" / "execution_errors"


def write_task_failure_markdown(
    payload: TaskFailureReportInput,
    *,
    errors_dir: Path | None = None,
) -> Path:
    base = errors_dir if errors_dir is not None else default_execution_errors_dir()
    base.mkdir(parents=True, exist_ok=True)
    t = payload.task
    filename = f"{t.task_id}-{t.agent_name}.md"
    path = base / filename
    body = _render_markdown(payload)
    path.write_text(body, encoding="utf-8")
    logger.info("Wrote execution error report to %s", path)
    return path


def _render_markdown(payload: TaskFailureReportInput) -> str:
    t = payload.task
    ts = payload.timestamp_utc.astimezone(timezone.utc).isoformat()
    codex = payload.codex
    val = payload.validation
    retry = t.retry.model_dump(mode="json")
    validation = t.validation.model_dump(mode="json") if t.validation is not None else None
    outputs = t.outputs.model_dump(mode="json") if t.outputs is not None else None
    context = t.context.model_dump(mode="json") if t.context is not None else None
    lines = [
        "# Workflow task failure",
        "",
        f"- **task_id**: `{t.task_id}`",
        f"- **agent_name**: `{t.agent_name}`",
        f"- **type**: `{t.type}`",
        "",
        "## Prompt",
        "",
        "```text",
        (t.prompt or "").strip(),
        "```",
        "",
        "## Context paths",
        "",
        "```json",
        json.dumps(context, indent=2),
        "```",
        "",
        "## Expected outputs",
        "",
        "```json",
        json.dumps(outputs, indent=2),
        "```",
        "",
        "## Validation definition",
        "",
        "```json",
        json.dumps(validation, indent=2),
        "```",
        "",
        "## Retry configuration",
        "",
        "```json",
        json.dumps(retry, indent=2),
        "```",
        "",
        "## Attempts and timing",
        "",
        f"- **attempts_performed**: {payload.attempts_performed}",
        f"- **failure_timestamp_utc**: {ts}",
        "",
        "## Codex process",
        "",
        f"- **return_code**: {codex.returncode}",
        "",
        "### stdout",
        "",
        "```text",
        codex.stdout.rstrip(),
        "```",
        "",
        "### stderr",
        "",
        "```text",
        codex.stderr.rstrip(),
        "```",
        "",
        "## Validation result",
        "",
        f"- **ok**: {val.ok}",
        f"- **detail**: {val.detail}",
        "",
        "## Why this task failed",
        "",
        "The task was marked as permanently failed because output validation did not succeed "
        "within the configured `max_attempts` budget. Success is determined by validation, not "
        "only by a zero exit code from Codex.",
        "",
    ]
    return "\n".join(lines) + "\n"
