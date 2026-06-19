from __future__ import annotations

from pathlib import Path

import pytest

from orcostrator.llm.registry import AgentRegistry, AgentRegistryError


def _write_agent(cwd: Path, name: str, body: str) -> None:
    agents = cwd / ".orcostrator" / "agents"
    agents.mkdir(parents=True, exist_ok=True)
    (agents / name).write_text(body, encoding="utf-8")


def test_load_and_validate(tmp_path: Path) -> None:
    _write_agent(
        tmp_path,
        "codex.yaml",
        'provider_name: codex\ncommand: ["codex", "exec"]\nmodels:\n  gpt-5.4: "frontier"\n',
    )
    registry = AgentRegistry.load(tmp_path)

    assert registry.providers() == ["codex"]
    registry.validate("codex", "gpt-5.4")  # no raise
    assert "codex: gpt-5.4" in registry.describe_for_prompt()


def test_validate_unknown_model_raises(tmp_path: Path) -> None:
    _write_agent(
        tmp_path,
        "codex.yaml",
        'provider_name: codex\ncommand: ["codex"]\nmodels:\n  gpt-5.4: "x"\n',
    )
    registry = AgentRegistry.load(tmp_path)
    with pytest.raises(AgentRegistryError):
        registry.validate("codex", "nope")


def test_unknown_provider_raises(tmp_path: Path) -> None:
    registry = AgentRegistry.load(tmp_path)
    with pytest.raises(AgentRegistryError):
        registry.get("missing")


def test_missing_provider_name_is_error(tmp_path: Path) -> None:
    _write_agent(tmp_path, "bad.yaml", 'command: ["x"]\nmodels: {}\n')
    with pytest.raises(AgentRegistryError):
        AgentRegistry.load(tmp_path)
