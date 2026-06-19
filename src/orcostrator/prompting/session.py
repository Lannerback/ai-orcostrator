from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

logger = logging.getLogger(__name__)

_SESSION_FILE = "requirements.json"
_VERSION = 1


@dataclass
class SessionRound:
    questions: list[str]
    answers: str
    rationale: str | None


@dataclass
class RequirementsSession:
    version: int = _VERSION
    status: Literal["in_progress", "completed"] = "in_progress"
    seed_text: str = ""
    session_id: str | None = None
    rounds: list[SessionRound] = field(default_factory=list)
    final_rationale: str | None = None
    requirements_md_path: str | None = None


def save_session(session_dir: Path, session: RequirementsSession) -> Path:
    session_dir.mkdir(parents=True, exist_ok=True)
    path = session_dir / _SESSION_FILE
    data = asdict(session)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    logger.info("Session: saved to %s (status=%s, rounds=%s)", path, session.status, len(session.rounds))
    return path


def load_session(session_dir: Path) -> RequirementsSession | None:
    path = session_dir / _SESSION_FILE
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        logger.warning("Session: could not read %s: %s", path, exc)
        return None

    rounds = [
        SessionRound(
            questions=r.get("questions", []),
            answers=r.get("answers", ""),
            rationale=r.get("rationale"),
        )
        for r in raw.get("rounds", [])
    ]
    return RequirementsSession(
        version=raw.get("version", _VERSION),
        status=raw.get("status", "in_progress"),
        seed_text=raw.get("seed_text", ""),
        session_id=raw.get("session_id"),
        rounds=rounds,
        final_rationale=raw.get("final_rationale"),
        requirements_md_path=raw.get("requirements_md_path"),
    )
