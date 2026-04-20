import pytest

from orcostrator.workflow.schema import WorkflowParseError, parse_workflow_json

_VALID = """[
  {
    "task_id": "t1",
    "agent_name": "codex",
    "type": "agent_task",
    "provider": "codex",
    "model": "gpt-5",
    "prompt": "Do the thing",
    "context": {"paths": ["src/"]},
    "retry": {"max_attempts": 2},
    "may_require_clarification": false,
    "dependencies": []
  }
]"""


def test_parse_workflow_json_valid() -> None:
    tasks = parse_workflow_json(_VALID)
    assert len(tasks) == 1
    assert tasks[0].task_id == "t1"
    assert tasks[0].type == "agent_task"


def test_parse_workflow_json_invalid_type() -> None:
    bad = _VALID.replace('"agent_task"', '"wrong"')
    with pytest.raises(WorkflowParseError) as exc:
        parse_workflow_json(bad)
    assert "validation" in str(exc.value).lower() or "agent_task" in str(exc.value)


def test_parse_workflow_json_missing_agent_fields() -> None:
    bad = _VALID.replace('"provider": "codex",\n    "model": "gpt-5",\n    ', "")
    with pytest.raises(WorkflowParseError) as exc:
        parse_workflow_json(bad)
    assert "provider" in str(exc.value) or "model" in str(exc.value)
