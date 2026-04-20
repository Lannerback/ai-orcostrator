from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from orcostrator.execution.codex_executor import CodexExecutionResult, build_instruction_prompt
from orcostrator.execution.engine import run_workflow_execution
from orcostrator.execution.error_reporter import TaskFailureReportInput, write_task_failure_markdown
from orcostrator.execution.exceptions import PermanentTaskFailure, WorkflowGraphValidationError, WorkflowLoadError
from orcostrator.execution.retry import run_with_max_attempts
from orcostrator.execution.validators.base import ValidationOutcome
from orcostrator.execution.validators.file_exists import FileExistsValidator
from orcostrator.execution.workflow_loader import load_workflow_tasks
from orcostrator.execution.workflow_models import WorkflowTask
from orcostrator.execution.workflow_validator import validate_workflow_graph
from orcostrator.workflow.schema import TaskContext, TaskOutputs, TaskRetry, TaskValidation


def _task(
    task_id: str,
    *,
    task_type: str = "agent_task",
    dependencies: list[str] | None = None,
    validation_paths: list[str] | None = None,
    output_files: list[str] | None = None,
    context_paths: list[str] | None = None,
    max_attempts: int = 1,
) -> WorkflowTask:
    payload: dict[str, object] = dict(
        task_id=task_id,
        agent_name="test-agent",
        type=task_type,
        retry=TaskRetry(max_attempts=max_attempts),
        may_require_clarification=False,
        dependencies=list(dependencies or []),
    )
    if task_type in {"agent_task", "codex_task"}:
        payload.update(
            provider="codex",
            model="gpt-5",
            prompt="do work",
            context=TaskContext(paths=context_paths or ["."]),
            outputs=TaskOutputs(files=output_files or ["marker.txt"]),
            validation=TaskValidation(type="file_exists", paths=validation_paths or ["marker.txt"]),
        )
    elif task_type == "shell_task":
        payload.update(
            command=["echo", "ok"],
            validation=TaskValidation(type="file_exists", paths=validation_paths or ["marker.txt"]),
        )
    elif task_type == "file_task":
        payload.update(
            operation="create_directories",
            targets=["build/"],
            validation=TaskValidation(type="file_exists", paths=validation_paths or ["build/"]),
        )
    elif task_type == "validation_task":
        payload.update(
            validation=TaskValidation(type="file_exists", paths=validation_paths or ["marker.txt"]),
        )
    return WorkflowTask(**payload)


def _write_workflow(path: Path, tasks: list[WorkflowTask]) -> None:
    payload = [t.model_dump(mode="json") for t in tasks]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


class FakeCodex:
    def __init__(self, handler) -> None:
        self.handler = handler
        self.calls: list[str] = []

    def run(self, repo_root: Path, task: WorkflowTask) -> CodexExecutionResult:
        self.calls.append(task.task_id)
        return self.handler(repo_root, task)


def test_load_workflow_tasks_valid(tmp_path: Path) -> None:
    t = _task("a")
    p = tmp_path / "workflow.json"
    _write_workflow(p, [t])
    loaded = load_workflow_tasks(p)
    assert len(loaded) == 1
    assert loaded[0].task_id == "a"


def test_load_workflow_tasks_invalid_json(tmp_path: Path) -> None:
    p = tmp_path / "bad.json"
    p.write_text("{not json", encoding="utf-8")
    with pytest.raises(WorkflowLoadError) as exc:
        load_workflow_tasks(p)
    assert "Invalid JSON" in str(exc.value)


def test_validate_duplicate_task_ids() -> None:
    tasks = [_task("x"), _task("x")]
    with pytest.raises(WorkflowGraphValidationError) as exc:
        validate_workflow_graph(tasks, allowed_task_types={"agent_task", "shell_task", "file_task", "validation_task"})
    assert "Duplicate" in str(exc.value)


def test_validate_unknown_dependency() -> None:
    tasks = [_task("a", dependencies=["missing"])]
    with pytest.raises(WorkflowGraphValidationError) as exc:
        validate_workflow_graph(tasks, allowed_task_types={"agent_task", "shell_task", "file_task", "validation_task"})
    assert "unknown" in str(exc.value).lower()


def test_validate_cycle() -> None:
    tasks = [_task("a", dependencies=["b"]), _task("b", dependencies=["a"])]
    with pytest.raises(WorkflowGraphValidationError) as exc:
        validate_workflow_graph(tasks, allowed_task_types={"agent_task", "shell_task", "file_task", "validation_task"})
    assert "circular" in str(exc.value).lower()


def test_file_exists_validator_passes(tmp_path: Path) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    (tmp_path / "node_modules").mkdir()
    v = FileExistsValidator(["f.txt", "node_modules/"])
    out = v.validate(tmp_path)
    assert out.ok


def test_file_exists_validator_directory_vs_file_fails(tmp_path: Path) -> None:
    (tmp_path / "f.txt").write_text("x", encoding="utf-8")
    v = FileExistsValidator(["f.txt"])
    out = v.validate(tmp_path)
    assert out.ok
    v2 = FileExistsValidator(["f.txt/"])
    out2 = v2.validate(tmp_path)
    assert not out2.ok


def test_file_exists_validator_fails(tmp_path: Path) -> None:
    v = FileExistsValidator(["nope.txt", "missing_dir/"])
    out = v.validate(tmp_path)
    assert not out.ok


def test_run_with_max_attempts_retries_and_stops() -> None:
    calls: list[int] = []

    def fn(attempt: int) -> tuple[bool, int]:
        calls.append(attempt)
        return False, attempt

    ok, last, used = run_with_max_attempts(3, fn)
    assert not ok
    assert last == 3
    assert used == 3
    assert calls == [1, 2, 3]


def test_run_with_max_attempts_succeeds_early() -> None:
    def fn(attempt: int) -> tuple[bool, int]:
        return attempt >= 2, attempt

    ok, last, used = run_with_max_attempts(3, fn)
    assert ok
    assert last == 2
    assert used == 2


def test_error_report_written(tmp_path: Path) -> None:
    err_dir = tmp_path / "execution_errors"
    task = _task("init_project", validation_paths=["pkg.json"], output_files=["pkg.json"])
    codex = CodexExecutionResult(returncode=1, stdout="out", stderr="err")
    payload = TaskFailureReportInput(
        task=task,
        attempts_performed=2,
        codex=codex,
        validation=ValidationOutcome(ok=False, detail="Missing files: pkg.json"),
        timestamp_utc=datetime(2026, 1, 2, tzinfo=timezone.utc),
    )
    path = write_task_failure_markdown(payload, errors_dir=err_dir)
    assert path.is_file()
    text = path.read_text(encoding="utf-8")
    assert "init_project" in text
    assert "test-agent" in text
    assert "stdout" in text
    assert "out" in text
    assert "stderr" in text
    assert path.name == "init_project-test-agent.md"


def test_graph_execution_order(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def handler(r: Path, task: WorkflowTask) -> CodexExecutionResult:
        if task.task_id == "t1":
            (r / "a.txt").write_text("a", encoding="utf-8")
        else:
            (r / "b.txt").write_text("b", encoding="utf-8")
        return CodexExecutionResult(0, "", "")

    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n    - shell_task\n    - file_task\n    - validation_task\n",
        encoding="utf-8",
    )
    tasks = [
        _task("t1", validation_paths=["a.txt"], output_files=["a.txt"]),
        _task("t2", dependencies=["t1"], validation_paths=["b.txt"], output_files=["b.txt"]),
    ]
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, tasks)
    fake = FakeCodex(handler)
    state = run_workflow_execution(wf, repo, codex=fake)
    assert fake.calls == ["t1", "t2"]
    assert state.get("completed") == ["t1", "t2"]


def test_graph_stops_on_permanent_failure(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def handler(r: Path, task: WorkflowTask) -> CodexExecutionResult:
        if task.task_id == "t1":
            (r / "a.txt").write_text("a", encoding="utf-8")
        return CodexExecutionResult(0, "", "")

    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n    - shell_task\n    - file_task\n    - validation_task\n",
        encoding="utf-8",
    )
    tasks = [
        _task("t1", validation_paths=["a.txt"], output_files=["a.txt"]),
        _task("t2", dependencies=["t1"], validation_paths=["missing.txt"], output_files=["missing.txt"]),
        _task("t3", dependencies=["t2"], validation_paths=["c.txt"], output_files=["c.txt"]),
    ]
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, tasks)
    fake = FakeCodex(handler)
    err = tmp_path / "errs"
    with pytest.raises(PermanentTaskFailure):
        run_workflow_execution(wf, repo, codex=fake, errors_dir=err)
    assert fake.calls == ["t1", "t2"]
    report = err / "t2-test-agent.md"
    assert report.is_file()


def test_retry_until_validation_passes(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    counts: dict[str, int] = {}

    def handler(r: Path, task: WorkflowTask) -> CodexExecutionResult:
        counts[task.task_id] = counts.get(task.task_id, 0) + 1
        if counts[task.task_id] >= 2:
            (r / "out.txt").write_text("ok", encoding="utf-8")
        return CodexExecutionResult(0, str(counts[task.task_id]), "")

    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n    - shell_task\n    - file_task\n    - validation_task\n",
        encoding="utf-8",
    )
    tasks = [_task("only", validation_paths=["out.txt"], max_attempts=3)]
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, tasks)
    fake = FakeCodex(handler)
    state = run_workflow_execution(wf, repo, codex=fake)
    assert counts["only"] == 2
    assert state.get("completed") == ["only"]


def test_retry_max_attempts_is_clamped_by_config(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    counts: dict[str, int] = {}

    def handler(r: Path, task: WorkflowTask) -> CodexExecutionResult:
        counts[task.task_id] = counts.get(task.task_id, 0) + 1
        return CodexExecutionResult(0, "ok", "")

    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n  max_attempts: 1\n",
        encoding="utf-8",
    )
    tasks = [_task("only", validation_paths=["missing.txt"], max_attempts=3)]
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, tasks)
    fake = FakeCodex(handler)
    with pytest.raises(PermanentTaskFailure):
        run_workflow_execution(wf, repo, codex=fake)
    assert counts["only"] == 1


def test_build_instruction_prompt_includes_ordered_paths() -> None:
    t = _task("x", context_paths=[".", "docs/"])
    p = build_instruction_prompt(t)
    lines = [ln.strip() for ln in p.splitlines()]
    i = lines.index("Task context paths (declared, in order):")
    assert lines[i + 1 : i + 3] == ["- .", "- docs/"]


def test_empty_workflow_run(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    wf = tmp_path / "workflow.json"
    wf.write_text("[]", encoding="utf-8")
    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n    - shell_task\n    - file_task\n    - validation_task\n",
        encoding="utf-8",
    )
    state = run_workflow_execution(wf, repo, codex=FakeCodex(lambda r, t: CodexExecutionResult(0, "", "")))
    assert state.get("completed") == []


def test_shell_task_execution(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - shell_task\n",
        encoding="utf-8",
    )
    task = WorkflowTask(
        task_id="sh",
        agent_name="test-agent",
        type="shell_task",
        command=["/bin/sh", "-c", "echo shell-ok > shell.txt"],
        validation=TaskValidation(type="file_exists", paths=["shell.txt"]),
        retry=TaskRetry(max_attempts=1),
        may_require_clarification=False,
        dependencies=[],
    )
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, [task])
    state = run_workflow_execution(wf, repo, codex=FakeCodex(lambda r, t: CodexExecutionResult(0, "", "")))
    assert state.get("completed") == ["sh"]
    assert (repo / "shell.txt").is_file()


def test_file_task_execution(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - file_task\n",
        encoding="utf-8",
    )
    task = WorkflowTask(
        task_id="mk",
        agent_name="test-agent",
        type="file_task",
        operation="create_directories",
        targets=["src/", "src/services/"],
        validation=TaskValidation(type="file_exists", paths=["src/", "src/services/"]),
        retry=TaskRetry(max_attempts=1),
        may_require_clarification=False,
        dependencies=[],
    )
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, [task])
    state = run_workflow_execution(wf, repo, codex=FakeCodex(lambda r, t: CodexExecutionResult(0, "", "")))
    assert state.get("completed") == ["mk"]
    assert (repo / "src").is_dir()
    assert (repo / "src" / "services").is_dir()


def test_validation_task_behavior(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "artifact.txt").write_text("ok", encoding="utf-8")
    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - validation_task\n",
        encoding="utf-8",
    )
    task = WorkflowTask(
        task_id="val",
        agent_name="test-agent",
        type="validation_task",
        validation=TaskValidation(type="file_exists", paths=["artifact.txt"]),
        retry=TaskRetry(max_attempts=1),
        may_require_clarification=False,
        dependencies=[],
    )
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, [task])
    state = run_workflow_execution(wf, repo, codex=FakeCodex(lambda r, t: CodexExecutionResult(0, "", "")))
    assert state.get("completed") == ["val"]


def test_execute_specific_task_only(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()

    def handler(r: Path, task: WorkflowTask) -> CodexExecutionResult:
        (r / f"{task.task_id}.txt").write_text(task.task_id, encoding="utf-8")
        return CodexExecutionResult(0, "", "")

    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n",
        encoding="utf-8",
    )
    tasks = [
        _task("t1", output_files=["t1.txt"], validation_paths=["t1.txt"]),
        _task("t2", dependencies=["t1"], output_files=["t2.txt"], validation_paths=["t2.txt"]),
    ]
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, tasks)
    fake = FakeCodex(handler)

    state = run_workflow_execution(wf, repo, task_id="t2", codex=fake)

    assert fake.calls == ["t2"]
    assert state.get("completed") == ["t2"]
    assert not (repo / "t1.txt").exists()
    assert (repo / "t2.txt").exists()


def test_execute_specific_task_unknown_id_fails(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    config_dir = repo / ".orcostrator"
    config_dir.mkdir()
    (config_dir / "config.yaml").write_text(
        "workflow:\n  allowed_task_types:\n    - agent_task\n",
        encoding="utf-8",
    )
    wf = tmp_path / "workflow.json"
    _write_workflow(wf, [_task("existing")])

    with pytest.raises(WorkflowGraphValidationError) as exc:
        run_workflow_execution(
            wf,
            repo,
            task_id="missing",
            codex=FakeCodex(lambda r, t: CodexExecutionResult(0, "", "")),
        )
    assert "Unknown task_id" in str(exc.value)
