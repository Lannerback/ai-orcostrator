from __future__ import annotations

import logging
from pathlib import Path

from orcostrator.execution.workflow_models import WorkflowTask

logger = logging.getLogger(__name__)

# Stable plan sections injected verbatim into every agent (the guardrails). Matched case-insensitively
# against the text of each `## ` heading in plan.md.
_GLOBAL_SECTION_KEYWORDS: tuple[str, ...] = ("objective", "constraint", "technolog", "architecture")

_PLAN_RELATIVE_PATH = Path("plans") / "plan.md"


def load_plan_text(repo_root: Path) -> str | None:
    plan_path = repo_root / _PLAN_RELATIVE_PATH
    if not plan_path.is_file():
        return None
    return plan_path.read_text(encoding="utf-8")


def extract_global_context(plan_text: str, keywords: tuple[str, ...] = _GLOBAL_SECTION_KEYWORDS) -> str:
    """Return only the stable `## ` sections (objective/constraints/tech/architecture) from a plan."""
    sections = _split_sections(plan_text)
    kept = [body for title, body in sections if any(k in title.lower() for k in keywords)]
    return "\n\n".join(kept).strip()


def _split_sections(plan_text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, str]] = []
    current_title: str | None = None
    current_lines: list[str] = []
    for line in plan_text.splitlines():
        if line.startswith("## "):
            if current_title is not None:
                sections.append((current_title, "\n".join([f"## {current_title}", *current_lines]).strip()))
            current_title = line[3:].strip()
            current_lines = []
        elif current_title is not None:
            current_lines.append(line)
    if current_title is not None:
        sections.append((current_title, "\n".join([f"## {current_title}", *current_lines]).strip()))
    return sections


def _has_raised_fields(task: WorkflowTask) -> bool:
    return bool(task.objective or task.instructions or task.acceptance_criteria or task.plan_refs)


def build_agent_instruction(task: WorkflowTask, plan_text: str | None) -> str:
    """Assemble the layered instruction handed to an execution agent.

    Layers: global plan guardrails (always, small) + the task brief + a pointer to the relevant
    plan sections. The full plan is inlined only when ``include_full_plan`` is set. Tasks authored in
    the legacy (prompt-only) shape fall back to the original prompt + context-paths rendering.
    """
    if not _has_raised_fields(task):
        return _legacy_instruction(task)

    parts: list[str] = []

    if plan_text:
        if task.include_full_plan:
            parts.append("# Project plan (full)\n\n" + plan_text.strip())
        else:
            header = extract_global_context(plan_text)
            if header:
                parts.append("# Project context (constraints & architecture you must honor)\n\n" + header)

    brief: list[str] = ["# Your task"]
    if task.objective:
        brief.append(f"**Objective:** {task.objective}")
    body = (task.instructions or task.prompt or "").strip()
    if body:
        brief.append(body)
    if task.requirement_ids:
        brief.append("**Requirements satisfied:** " + ", ".join(task.requirement_ids))
    paths = list(task.context.paths) if task.context is not None else []
    if paths:
        brief.append("**Context paths:**\n" + "\n".join(f"- {p}" for p in paths))
    if task.plan_refs and not task.include_full_plan:
        brief.append(
            "**Relevant plan sections** — read `plans/plan.md` for detail: " + ", ".join(task.plan_refs)
        )
    if task.acceptance_criteria:
        brief.append(
            "**Acceptance criteria (your work is done only when all hold):**\n"
            + "\n".join(f"- {c}" for c in task.acceptance_criteria)
        )
    parts.append("\n\n".join(brief))

    return "\n\n---\n\n".join(parts).strip() + "\n"


def _legacy_instruction(task: WorkflowTask) -> str:
    paths = list(task.context.paths) if task.context is not None else []
    parts = [(task.prompt or "").strip(), "", "Task context paths (declared, in order):"]
    parts.extend(f"- {p}" for p in paths) if paths else parts.append("(none)")
    return "\n".join(parts).strip() + "\n"
