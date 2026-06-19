from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ClaudeCliError(RuntimeError):
    pass


@dataclass(frozen=True)
class ClaudeTurn:
    text: str
    session_id: str


class ClaudeCliClient:
    """Facade over the `claude` CLI in print mode (one process per turn).

    Multi-turn conversations are continued by passing the previous turn's
    ``session_id`` back via ``resume``.
    """

    def __init__(
        self,
        *,
        cwd: Path,
        model: str = "haiku",
        allowed_tools: tuple[str, ...] = ("Read", "Grep", "Glob"),
        timeout_s: float = 600.0,
        binary: str = "claude",
    ) -> None:
        self._cwd = cwd
        self._model = model
        self._allowed_tools = allowed_tools
        self._timeout = timeout_s
        self._binary = binary

    def send(
        self,
        prompt: str,
        *,
        system: str | None = None,
        resume: str | None = None,
        allowed_tools: tuple[str, ...] | None = None,
    ) -> ClaudeTurn:
        argv = [
            self._binary,
            "-p",
            prompt,
            "--model",
            self._model,
            "--output-format",
            "json",
        ]
        # Use per-call override when provided, else fall back to instance default.
        effective_tools = allowed_tools if allowed_tools is not None else self._allowed_tools
        for tool in effective_tools:
            argv += ["--allowedTools", tool]
        if system:
            argv += ["--append-system-prompt", system]
        if resume:
            argv += ["--resume", resume]

        logger.info("Claude CLI: sending turn (resume=%s, model=%s)", bool(resume), self._model)
        try:
            completed = subprocess.run(
                argv,
                cwd=str(self._cwd),
                capture_output=True,
                text=True,
                timeout=self._timeout,
                check=False,
            )
        except FileNotFoundError as exc:
            raise ClaudeCliError(
                f"`{self._binary}` not found on PATH. Install Claude Code CLI."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ClaudeCliError(f"Claude CLI timed out after {self._timeout}s") from exc

        if completed.returncode != 0:
            stderr = (completed.stderr or "").strip()
            raise ClaudeCliError(
                f"Claude CLI exited with code {completed.returncode}: {stderr[:2000]}"
            )

        return self._parse(completed.stdout)

    def _parse(self, stdout: str) -> ClaudeTurn:
        try:
            data: dict[str, Any] = json.loads(stdout)
        except json.JSONDecodeError as exc:
            raise ClaudeCliError("Claude CLI returned invalid JSON") from exc

        if data.get("is_error"):
            raise ClaudeCliError(f"Claude CLI reported an error: {data.get('result', '')[:2000]}")

        result = data.get("result")
        session_id = data.get("session_id")
        if not isinstance(result, str):
            raise ClaudeCliError("Claude CLI response missing string 'result'")
        if not isinstance(session_id, str):
            raise ClaudeCliError("Claude CLI response missing 'session_id'")

        logger.info("Claude CLI: received turn (%s chars)", len(result))
        return ClaudeTurn(text=result, session_id=session_id)
