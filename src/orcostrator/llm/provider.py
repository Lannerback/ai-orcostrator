from __future__ import annotations

from typing import Protocol

from orcostrator.llm.claude_cli import ClaudeCliClient


class TextLLM(Protocol):
    """One-shot text generation: a system prompt + a user message produce a single text reply.

    Decouples the generation graphs (plan, workflow) from any concrete provider so they can be
    unit-tested with a fake. The refiner uses the conversational ``ClaudeCliClient`` directly; the
    single-shot generators depend only on this narrower contract.
    """

    def generate(self, system: str, user: str) -> str: ...


class ClaudeTextLLM:
    """Adapts a model-bound ``ClaudeCliClient`` to the one-shot ``TextLLM`` contract."""

    def __init__(self, client: ClaudeCliClient) -> None:
        self._client = client

    def generate(self, system: str, user: str) -> str:
        return self._client.send(user, system=system).text
