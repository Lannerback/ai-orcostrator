import pytest

from orcostrator.workflow.schema import WorkflowParseError, parse_workflow_json

_VALID = """[
  {
    "task_id": "t1",
    "agent_name": "codex",
    "type": "codex_task",
    "prompt": "Do the thing",
    "context": {"paths": ["src/"]},
    "outputs": {"files": ["out.txt"]},
    "validation": {"type": "file_exists", "paths": ["out.txt"]},
    "retry": {"max_attempts": 2},
    "may_require_clarification": false,
    "dependencies": []
  }
]"""


def test_parse_workflow_json_valid() -> None:
    tasks = parse_workflow_json(_VALID)
    assert len(tasks) == 1
    assert tasks[0].task_id == "t1"
    assert tasks[0].type == "codex_task"


def test_parse_workflow_json_invalid_type() -> None:
    bad = _VALID.replace('"codex_task"', '"wrong"')
    with pytest.raises(WorkflowParseError) as exc:
        parse_workflow_json(bad)
    assert "validation" in str(exc.value).lower() or "codex_task" in str(exc.value)
