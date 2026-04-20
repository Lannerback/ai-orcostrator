from __future__ import annotations

import os
from pathlib import Path

import pytest

from orcostrator.config import OrcostratorConfig
from orcostrator.graphs.plan import run_plan_graph
from orcostrator.planning.plan_quality import analyze_oversplitting


def _validate_plan_is_coherent(plan_md: str) -> None:
    required_headings = [
        "## Project Goal and Scope",
        "## Assumptions and Constraints",
        "## Detailed Task Breakdown",
        "## File and Architecture Definition",
        "## Dependencies Between Tasks",
        "## Validation Strategy",
        "## Risks and Open Questions",
    ]
    for h in required_headings:
        assert h in plan_md, f"missing required heading: {h}"

    # Task breakdown should exist and have numbered tasks.
    assert any(line.lstrip().startswith("1.") for line in plan_md.splitlines()), "no numbered tasks detected"

    metrics = analyze_oversplitting(plan_md)

    # Key quality constraint: avoid splitting the same file into lots of tiny tasks.
    # (Generic check; not CRUD-specific.)
    for path, nums in metrics.file_references.items():
        if path.endswith("/"):
            continue
        assert len(nums) <= 2, f"file {path!r} referenced by too many tasks: {nums}"


class DeterministicPlannerClient:
    """
    A deterministic stand-in for OllamaClient.

    The point of this test is to validate OrcoStrator's plan pipeline (refine + quality enforcement)
    and plan-shape constraints, without relying on a real local LLM.
    """

    def __init__(self) -> None:
        self.calls: list[str] = []

    def chat(self, system: str, user: str) -> str:
        self.calls.append(system.splitlines()[0].strip())
        # Ensure the pipeline is actually passing requirements content through.
        assert "Project requirements:" in user
        assert "Simple Notes API" in user or "notes" in user.lower()

        # Return an intentionally oversplit draft/refine output; the planner's deterministic
        # post-processing must merge consecutive tasks that touch the same file.
        return """# Implementation Plan: Simple Notes API

## Project Goal and Scope
- goal

## Assumptions and Constraints
- constraints

## Detailed Task Breakdown

1. **Set up Project Directory Structure**
   - Objective: Create necessary directories.
   - Files/Directories Impacted: `src/`, `src/routes/`, `src/services/`
   - Expected Outputs: `src/`, `src/routes/`, `src/services/`
   - Validation Expectations: Ensure directories exist.

2. **Create Note Route Handler**
   - Objective: POST /notes
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: File exists.

3. **Create Get All Notes Route Handler**
   - Objective: GET /notes
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: File exists.

4. **Create Get Note by ID Route Handler**
   - Objective: GET /notes/:id
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: File exists.

5. **Create Delete Note Route Handler**
   - Objective: DELETE /notes/:id
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: File exists.

## File and Architecture Definition
- x

## Dependencies Between Tasks
- x

## Validation Strategy
- x

## Risks and Open Questions
- x
"""


def test_test_project_plan_md_is_coherent_readonly() -> None:
    """
    Generates tests/test-project/plans/plan.md from tests/test-project/requirements.md
    and validates coherence/quality.

    This intentionally writes the output plan into tests/test-project/plans/plan.md,
    matching the local "golden path" you use to inspect planner quality.
    """
    project_dir = Path("tests/test-project").resolve()
    req_path = (project_dir / "requirements.md").resolve()
    assert req_path.is_file(), f"missing fixture requirements at {req_path}"

    cfg = OrcostratorConfig()
    cfg.plans_dir = "plans"
    cfg.planning.refine.mode = "always"

    client = DeterministicPlannerClient()
    run_plan_graph(client, cfg, project_dir, requirements_path=req_path)

    plan_path = (project_dir / "plans" / "plan.md").resolve()
    assert plan_path.is_file(), f"expected planner to write {plan_path}"
    plan_md = plan_path.read_text(encoding="utf-8")
    _validate_plan_is_coherent(plan_md)


def test_regenerate_test_project_plan_md_and_analyze() -> None:
    """
    Regenerates tests/test-project/plans/plan.md and validates it.

    This is skipped by default to avoid rewriting a tracked fixture during normal test runs.
    Enable explicitly when you want to update/verify the fixture:
      ORCOSTRATOR_REGENERATE_TEST_PROJECT_PLAN=1 UV_CACHE_DIR=.uv-cache uv run pytest -q
    """
    if os.environ.get("ORCOSTRATOR_REGENERATE_TEST_PROJECT_PLAN") != "1":
        pytest.skip("Set ORCOSTRATOR_REGENERATE_TEST_PROJECT_PLAN=1 to rewrite tests/test-project/plans/plan.md")

    project_dir = Path("tests/test-project").resolve()
    req_path = (project_dir / "requirements.md").resolve()
    assert req_path.is_file(), f"missing fixture requirements at {req_path}"

    cfg = OrcostratorConfig()
    # Keep defaults; refine enabled, mode auto. We'll ensure it runs and quality-enforces.
    cfg.plans_dir = "plans"
    cfg.planning.refine.mode = "always"

    client = DeterministicPlannerClient()
    run_plan_graph(client, cfg, project_dir, requirements_path=req_path)

    plan_out = (project_dir / "plans" / "plan.md").read_text(encoding="utf-8")
    _validate_plan_is_coherent(plan_out)
