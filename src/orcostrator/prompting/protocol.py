from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Literal

from orcostrator.workflow.json_clean import clean_llm_json_object

ClarificationStatus = Literal["need_clarification", "ready_to_finalize"]


class ClarificationProtocolError(ValueError):
    pass


@dataclass(frozen=True)
class ClarificationResponse:
    status: ClarificationStatus
    questions: list[str] = field(default_factory=list)
    rationale: str | None = None


def parse_clarification_response(text: str) -> ClarificationResponse:
    try:
        raw = json.loads(clean_llm_json_object(text))
    except (ValueError, json.JSONDecodeError) as exc:
        raise ClarificationProtocolError(f"Clarification stage did not return valid JSON: {exc}") from exc

    if not isinstance(raw, dict):
        raise ClarificationProtocolError("Clarification JSON is not an object")

    status = raw.get("status")
    if status not in ("need_clarification", "ready_to_finalize"):
        raise ClarificationProtocolError(f"Invalid clarification status: {status!r}")

    questions_raw = raw.get("questions") or []
    if not isinstance(questions_raw, list) or any(not isinstance(q, str) for q in questions_raw):
        raise ClarificationProtocolError("Clarification 'questions' must be a list of strings")

    rationale = raw.get("rationale")
    if rationale is not None and not isinstance(rationale, str):
        raise ClarificationProtocolError("Clarification 'rationale' must be a string or null")

    if status == "need_clarification" and not questions_raw:
        raise ClarificationProtocolError("status=need_clarification requires at least one question")

    return ClarificationResponse(
        status=status,
        questions=list(questions_raw),
        rationale=rationale,
    )
