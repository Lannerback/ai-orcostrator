from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)


class AgentRegistryError(ValueError):
    pass


@dataclass(frozen=True)
class AgentSpec:
    provider: str
    command: list[str]
    models: frozenset[str]


class AgentRegistry:
    """Loads execution-agent definitions from ``.orcostrator/agents/*.yaml``.

    Each YAML declares a ``provider_name``, an invocation ``command``, and a ``models`` map. The
    registry validates that a workflow task's ``provider``/``model`` pair is one the user actually
    configured, so the workflow generator can only target real agents.
    """

    def __init__(self, specs: dict[str, AgentSpec]) -> None:
        self._specs = specs

    @classmethod
    def load(cls, cwd: Path) -> AgentRegistry:
        agents_dir = cwd / ".orcostrator" / "agents"
        specs: dict[str, AgentSpec] = {}
        if agents_dir.is_dir():
            for path in sorted(agents_dir.glob("*.yaml")):
                spec = cls._parse_spec(path)
                specs[spec.provider] = spec
        logger.info("Agent registry loaded (%s provider(s): %s)", len(specs), ", ".join(sorted(specs)))
        return cls(specs)

    @staticmethod
    def _parse_spec(path: Path) -> AgentSpec:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise AgentRegistryError(f"Agent config {path.name} is not a mapping")
        provider = raw.get("provider_name")
        if not isinstance(provider, str) or not provider:
            raise AgentRegistryError(f"Agent config {path.name} missing 'provider_name'")
        command = raw.get("command")
        if not isinstance(command, list) or not all(isinstance(c, str) for c in command):
            raise AgentRegistryError(f"Agent config {path.name} 'command' must be a list of strings")
        models_raw = raw.get("models") or {}
        if not isinstance(models_raw, dict):
            raise AgentRegistryError(f"Agent config {path.name} 'models' must be a mapping")
        return AgentSpec(provider=provider, command=list(command), models=frozenset(models_raw))

    def providers(self) -> list[str]:
        return sorted(self._specs)

    def get(self, provider: str) -> AgentSpec:
        spec = self._specs.get(provider)
        if spec is None:
            raise AgentRegistryError(
                f"Unknown provider {provider!r}. Configured: {', '.join(self.providers()) or '(none)'}"
            )
        return spec

    def validate(self, provider: str, model: str) -> None:
        spec = self.get(provider)
        if model not in spec.models:
            raise AgentRegistryError(
                f"Model {model!r} is not configured for provider {provider!r}. "
                f"Available: {', '.join(sorted(spec.models)) or '(none)'}"
            )

    def describe_for_prompt(self) -> str:
        """A compact provider/model listing to inject into the workflow-generator prompt."""
        if not self._specs:
            return "(no execution agents configured)"
        lines: list[str] = []
        for provider in self.providers():
            models = ", ".join(sorted(self._specs[provider].models)) or "(none)"
            lines.append(f"- {provider}: {models}")
        return "\n".join(lines)
