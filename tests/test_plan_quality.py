from __future__ import annotations

from pathlib import Path

from orcostrator.config import OrcostratorConfig
from orcostrator.graphs.plan import run_plan_graph
from orcostrator.planning import analyze_oversplitting, should_refine_plan


_OVERSPLIT_PLAN = """# Implementation Plan

## Project Goal and Scope
- goal

## Assumptions and Constraints
- constraints

## Detailed Task Breakdown

1. **Create Entry Point**
   - Objective: x
   - Files/Directories Impacted: `src/index.ts`
   - Expected Outputs: `src/index.ts`
   - Validation Expectations: file exists

2. **Create Note Route Handler**
   - Objective: POST /notes
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: file exists

3. **Create Get All Notes Route Handler**
   - Objective: GET /notes
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: file exists

4. **Create Get Note by ID Route Handler**
   - Objective: GET /notes/:id
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: file exists

5. **Create Delete Note Route Handler**
   - Objective: DELETE /notes/:id
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: file exists

## File and Architecture Definition
- x

## Dependencies Between Tasks
- x

## Validation Strategy
- x

## Risks and Open Questions
- x
"""


_GROUPED_PLAN = """# Implementation Plan

## Project Goal and Scope
- goal

## Assumptions and Constraints
- constraints

## Detailed Task Breakdown

1. **Implement Notes Routes**
   - Objective: Implement POST /notes, GET /notes, GET /notes/:id, DELETE /notes/:id
   - Files/Directories Impacted: `src/routes/notes.ts`
   - Expected Outputs: `src/routes/notes.ts`
   - Validation Expectations: file exists

2. **Add Tests**
   - Objective: add tests
   - Files/Directories Impacted: `test/`
   - Expected Outputs: `test/notes.test.ts`
   - Validation Expectations: tests pass

## File and Architecture Definition
- x

## Dependencies Between Tasks
- x

## Validation Strategy
- x

## Risks and Open Questions
- x
"""


def test_analyze_oversplitting_repeated_file() -> None:
    metrics = analyze_oversplitting(_OVERSPLIT_PLAN)
    assert metrics.total_tasks == 5
    assert metrics.file_references.get("src/routes/notes.ts") == [2, 3, 4, 5]


def test_should_refine_plan_true_for_oversplitting() -> None:
    res = should_refine_plan(_OVERSPLIT_PLAN, max_task_count=12)
    assert res.should_refine
    assert any("repeated_files" in r for r in res.reasons)


def test_should_refine_plan_false_for_grouped_plan() -> None:
    res = should_refine_plan(_GROUPED_PLAN, max_task_count=12)
    assert not res.should_refine


class FakePlannerClient:
    def __init__(self, draft: str, refined: str) -> None:
        self.draft = draft
        self.refined = refined
        self.calls: list[str] = []

    def chat(self, system: str, user: str) -> str:
        self.calls.append(system.splitlines()[0].strip())
        if "plan refinement engine" in system.lower():
            return self.refined
        return self.draft


def test_plan_graph_runs_refine_in_auto_mode_when_triggered(tmp_path: Path) -> None:
    req = tmp_path / "requirements.md"
    req.write_text("# req\n", encoding="utf-8")

    config = OrcostratorConfig()
    client = FakePlannerClient(_OVERSPLIT_PLAN, _GROUPED_PLAN)

    run_plan_graph(client, config, tmp_path, requirements_path=req)
    out = (tmp_path / "plans" / "plan.md").read_text(encoding="utf-8")
    assert "Implement Notes Routes" in out
    assert len(client.calls) == 2


def test_plan_graph_skips_refine_when_not_triggered(tmp_path: Path) -> None:
    req = tmp_path / "requirements.md"
    req.write_text("# req\n", encoding="utf-8")

    config = OrcostratorConfig()
    client = FakePlannerClient(_GROUPED_PLAN, _GROUPED_PLAN)

    run_plan_graph(client, config, tmp_path, requirements_path=req)
    out = (tmp_path / "plans" / "plan.md").read_text(encoding="utf-8")
    assert "Implement Notes Routes" in out
    assert len(client.calls) == 1

