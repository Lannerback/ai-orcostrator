from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from orcostrator.llm.claude_cli import ClaudeCliClient, ClaudeCliError, ClaudeTurn
from orcostrator.prompting.clarifier import Clarifier
from orcostrator.prompting.protocol import (
    ClarificationProtocolError,
    ClarificationResponse,
    parse_clarification_response,
)
from orcostrator.prompting.session import (
    RequirementsSession,
    SessionRound,
    load_session,
    save_session,
)
from orcostrator.system_prompts import load_system_prompt

logger = logging.getLogger(__name__)

CLARIFICATION_SYSTEM_PROMPT = load_system_prompt("requirements.md")

_REPAIR_MESSAGE = (
    "Your previous reply could not be parsed. Respond with ONLY a small JSON object with these "
    "exact fields: status ('need_clarification' or 'ready_to_finalize'), questions (list of "
    "strings, empty if ready), rationale (string). No prose, no code fences, no other fields."
)

_FINALIZATION_PROMPT = """\
All clarification rounds are complete. Now write the complete requirements document in Markdown.

Use exactly these sections in this order:
## Overview
## Functional Requirements
## Non-Functional Requirements & Constraints
## Scope & Out of Scope
## Acceptance Criteria
## Open Assumptions

Number each functional requirement as R1, R2, … and reference those ids in Acceptance Criteria.
Output ONLY the markdown document — no preamble, no postamble, no JSON wrapper.\
"""


@dataclass(frozen=True)
class RequirementsResult:
    requirements_md: str
    rationale: str | None
    rounds: int


class RequirementsGatherer:
    """Two-phase requirements gathering: clarification loop (small JSON) → finalization (plain markdown)."""

    def __init__(
        self,
        client: ClaudeCliClient,
        clarifier: Clarifier,
        *,
        session_dir: Path,
        max_rounds: int = 8,
        max_parse_retries: int = 2,
    ) -> None:
        self._client = client
        self._clarifier = clarifier
        self._session_dir = session_dir
        self._max_rounds = max_rounds
        self._max_parse_retries = max_parse_retries

    # ------------------------------------------------------------------
    # Public entry points
    # ------------------------------------------------------------------

    def run(self, initial_text: str, *, existing_requirements: str | None = None) -> RequirementsResult:
        """Start a fresh session (overwrites any in-progress session on disk)."""
        logger.info("Requirements: starting new session (%s chars)", len(initial_text))
        session = RequirementsSession(seed_text=initial_text)
        save_session(self._session_dir, session)

        seed = self._build_seed_message(initial_text, existing_requirements)
        turn = self._client.send(seed, system=CLARIFICATION_SYSTEM_PROMPT)
        response, session_id = self._parse_with_retry(turn)
        session.session_id = session_id
        save_session(self._session_dir, session)

        return self._clarification_loop(session, response, session_id)

    def resume(self) -> RequirementsResult:
        """Resume from a saved in-progress session."""
        session = load_session(self._session_dir)
        if session is None:
            raise ClaudeCliError("No requirements session found. Run `orcostrator requirements \"<text>\"` first.")
        if session.status == "completed":
            raise ClaudeCliError(
                f"Session already completed. Requirements are at {session.requirements_md_path}. "
                "Run `orcostrator requirements \"<text>\"` to start a new session."
            )

        logger.info("Requirements: resuming session (%s prior rounds)", len(session.rounds))
        context = self._rebuild_context(session)
        turn = self._client.send(context, system=CLARIFICATION_SYSTEM_PROMPT)
        response, session_id = self._parse_with_retry(turn)
        session.session_id = session_id
        save_session(self._session_dir, session)

        return self._clarification_loop(session, response, session_id)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _clarification_loop(
        self,
        session: RequirementsSession,
        response: ClarificationResponse,
        session_id: str,
    ) -> RequirementsResult:
        for round_no in range(1, self._max_rounds + 1):
            if response.status == "ready_to_finalize":
                logger.info("Requirements: ready to finalize after %s round(s)", round_no - 1)
                session.final_rationale = response.rationale
                save_session(self._session_dir, session)
                return self._finalize(session)

            answers = self._clarifier.ask(response.questions)
            logger.info("Requirements: clarification round %s answered", round_no)

            round_data = SessionRound(
                questions=response.questions,
                answers=answers,
                rationale=response.rationale,
            )
            session.rounds.append(round_data)
            session.session_id = session_id
            save_session(self._session_dir, session)

            turn = self._client.send(answers, resume=session_id)
            response, session_id = self._parse_with_retry(turn)

        if response.status == "ready_to_finalize":
            session.final_rationale = response.rationale
            save_session(self._session_dir, session)
            return self._finalize(session)

        raise ClaudeCliError(f"Requirements did not converge after {self._max_rounds} clarification rounds")

    def _finalize(self, session: RequirementsSession) -> RequirementsResult:
        """Send a fresh call asking for plain-markdown output; no JSON parsing."""
        context = self._build_finalization_message(session)
        logger.info("Requirements: sending finalization request (fresh session)")
        turn = self._client.send(context, allowed_tools=())  # text generation only — no tools
        requirements_md = turn.text.strip()
        logger.info("Requirements: received document (%s chars)", len(requirements_md))
        session.status = "completed"
        save_session(self._session_dir, session)
        return RequirementsResult(
            requirements_md=requirements_md,
            rationale=session.final_rationale,
            rounds=len(session.rounds),
        )

    def _parse_with_retry(self, turn: ClaudeTurn) -> tuple[ClarificationResponse, str]:
        last_exc: ClarificationProtocolError | None = None
        for attempt in range(self._max_parse_retries + 1):
            try:
                return parse_clarification_response(turn.text), turn.session_id
            except ClarificationProtocolError as exc:
                last_exc = exc
                if attempt == self._max_parse_retries:
                    break
                logger.info("Requirements: invalid JSON, requesting repair (attempt %s)", attempt + 1)
                turn = self._client.send(_REPAIR_MESSAGE, resume=turn.session_id)
        raise ClaudeCliError(f"Requirements clarification returned unparseable output: {last_exc}") from last_exc

    # ------------------------------------------------------------------
    # Message builders
    # ------------------------------------------------------------------

    @staticmethod
    def _build_seed_message(initial_text: str, existing_requirements: str | None) -> str:
        if existing_requirements and existing_requirements.strip():
            return (
                "An existing requirements document is provided as baseline. Extend or refine it "
                "according to the developer's new input.\n\n"
                "=== Existing requirements.md ===\n"
                f"{existing_requirements.strip()}\n"
                "=== End existing requirements.md ===\n\n"
                f"Developer input:\n{initial_text}"
            )
        return initial_text

    @staticmethod
    def _rebuild_context(session: RequirementsSession) -> str:
        lines = [
            f"We were gathering requirements for: {session.seed_text}",
            "",
            "Prior conversation history (already completed):",
        ]
        for i, rnd in enumerate(session.rounds, 1):
            lines.append(f"\nRound {i}:")
            if rnd.rationale:
                lines.append(f"  Rationale: {rnd.rationale}")
            lines.append(f"  Questions asked: {rnd.questions}")
            lines.append(f"  Answers received: {rnd.answers}")
        lines.append("\nPlease continue the requirements gathering from where we left off.")
        return "\n".join(lines)

    @staticmethod
    def _build_finalization_message(session: RequirementsSession) -> str:
        lines = [
            f"Project description: {session.seed_text}",
            "",
        ]
        if session.rounds:
            lines.append("Gathered information from clarification rounds:")
            for i, rnd in enumerate(session.rounds, 1):
                lines.append(f"\nRound {i}:")
                if rnd.rationale:
                    lines.append(f"  Context: {rnd.rationale}")
                lines.append(f"  Questions: {rnd.questions}")
                lines.append(f"  Answers: {rnd.answers}")
            lines.append("")
        if session.final_rationale:
            lines.append(f"Summary of decisions: {session.final_rationale}")
            lines.append("")
        lines.append(_FINALIZATION_PROMPT)
        return "\n".join(lines)
