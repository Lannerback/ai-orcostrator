from __future__ import annotations

import json
from pathlib import Path

import pytest

from orcostrator.config import OrcostratorConfig
from orcostrator.graphs.requirements import run_requirements_graph
from orcostrator.llm.claude_cli import ClaudeCliError, ClaudeTurn
from orcostrator.prompting.persistence import write_requirements
from orcostrator.prompting.protocol import ClarificationProtocolError, parse_clarification_response
from orcostrator.prompting.requirements_gatherer import RequirementsGatherer
from orcostrator.prompting.session import RequirementsSession, SessionRound, load_session, save_session


# ---------------------------------------------------------------------------
# Fakes
# ---------------------------------------------------------------------------


class FakeClaudeClient:
    """Replays scripted turns in order; records (prompt, system, resume, allowed_tools) per send."""

    def __init__(self, turns: list[ClaudeTurn]) -> None:
        self._turns = list(turns)
        self.sends: list[tuple[str, str | None, str | None, tuple[str, ...] | None]] = []

    def send(
        self,
        prompt: str,
        *,
        system: str | None = None,
        resume: str | None = None,
        allowed_tools: tuple[str, ...] | None = None,
    ) -> ClaudeTurn:
        self.sends.append((prompt, system, resume, allowed_tools))
        if not self._turns:
            raise AssertionError("FakeClaudeClient ran out of scripted turns")
        return self._turns.pop(0)


class FakeClarifier:
    def __init__(self, answers: list[str]) -> None:
        self._answers = list(answers)
        self.asked: list[list[str]] = []

    def ask(self, questions: list[str]) -> str:
        self.asked.append(questions)
        return self._answers.pop(0)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_MD_DOC = "## Overview\nBuild X\n\n## Functional Requirements\nR1. Do the thing"


def _clarify_json(question: str = "Which module?") -> str:
    return json.dumps({"status": "need_clarification", "questions": [question], "rationale": "ambiguous"})


def _ready_json(rationale: str = "all clear") -> str:
    return json.dumps({"status": "ready_to_finalize", "questions": [], "rationale": rationale})


# ---------------------------------------------------------------------------
# Protocol parsing
# ---------------------------------------------------------------------------


def test_parse_need_clarification() -> None:
    resp = parse_clarification_response(_clarify_json())
    assert resp.status == "need_clarification"
    assert resp.questions == ["Which module?"]


def test_parse_ready_to_finalize() -> None:
    resp = parse_clarification_response(_ready_json())
    assert resp.status == "ready_to_finalize"
    assert resp.questions == []


def test_parse_handles_markdown_fences() -> None:
    text = "```json\n" + _ready_json() + "\n```"
    resp = parse_clarification_response(text)
    assert resp.status == "ready_to_finalize"


def test_parse_rejects_need_clarification_without_questions() -> None:
    bad = json.dumps({"status": "need_clarification", "questions": [], "rationale": "x"})
    with pytest.raises(ClarificationProtocolError, match="requires at least one question"):
        parse_clarification_response(bad)


def test_parse_rejects_unknown_status() -> None:
    bad = json.dumps({"status": "final", "questions": []})
    with pytest.raises(ClarificationProtocolError, match="Invalid clarification status"):
        parse_clarification_response(bad)


def test_parse_rejects_non_json() -> None:
    with pytest.raises(ClarificationProtocolError, match="did not return valid JSON"):
        parse_clarification_response("not json at all")


# ---------------------------------------------------------------------------
# Session persistence
# ---------------------------------------------------------------------------


def test_save_and_load_session(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    session = RequirementsSession(seed_text="build x", status="in_progress")
    session.rounds.append(SessionRound(questions=["Q?"], answers="A", rationale="r"))
    save_session(session_dir, session)

    loaded = load_session(session_dir)
    assert loaded is not None
    assert loaded.seed_text == "build x"
    assert len(loaded.rounds) == 1
    assert loaded.rounds[0].answers == "A"


def test_load_session_returns_none_when_missing(tmp_path: Path) -> None:
    assert load_session(tmp_path / "no-such-dir") is None


# ---------------------------------------------------------------------------
# RequirementsGatherer — normal flow
# ---------------------------------------------------------------------------


def test_gatherer_clarify_then_finalize(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([
        ClaudeTurn(text=_clarify_json("Which DB?"), session_id="s1"),
        ClaudeTurn(text=_ready_json("postgres chosen"), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),  # finalization (fresh call)
    ])
    clarifier = FakeClarifier(answers=["postgres"])

    result = RequirementsGatherer(client, clarifier, session_dir=session_dir).run("build an api")

    assert result.requirements_md == _MD_DOC
    assert result.rounds == 1
    assert clarifier.asked == [["Which DB?"]]


def test_gatherer_saves_session_after_each_round(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([
        ClaudeTurn(text=_clarify_json("Q1?"), session_id="s1"),
        ClaudeTurn(text=_clarify_json("Q2?"), session_id="s1"),
        ClaudeTurn(text=_ready_json(), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),
    ])
    clarifier = FakeClarifier(answers=["A1", "A2"])

    RequirementsGatherer(client, clarifier, session_dir=session_dir).run("build x")

    session = load_session(session_dir)
    assert session is not None
    assert session.status == "completed"
    assert len(session.rounds) == 2
    assert session.rounds[0].answers == "A1"
    assert session.rounds[1].answers == "A2"


def test_gatherer_finalization_is_fresh_call(tmp_path: Path) -> None:
    """Finalization must NOT resume the clarification session_id."""
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([
        ClaudeTurn(text=_ready_json(), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),
    ])
    clarifier = FakeClarifier(answers=[])

    RequirementsGatherer(client, clarifier, session_dir=session_dir).run("build x")

    # 1st send: clarification (with system prompt, no resume)
    _, sys1, res1, _ = client.sends[0]
    assert sys1 is not None  # system prompt was set
    assert res1 is None      # not a resume
    # 2nd send: finalization (no system prompt, no resume)
    _, sys2, res2, _ = client.sends[1]
    assert sys2 is None
    assert res2 is None


def test_gatherer_finalization_uses_no_tools(tmp_path: Path) -> None:
    """Finalization call must pass allowed_tools=() to disable all tool access."""
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([
        ClaudeTurn(text=_ready_json(), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),
    ])
    clarifier = FakeClarifier(answers=[])

    RequirementsGatherer(client, clarifier, session_dir=session_dir).run("build x")

    _, _, _, tools_finalize = client.sends[1]
    assert tools_finalize == ()


def test_gatherer_clarification_resumes_session(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([
        ClaudeTurn(text=_clarify_json(), session_id="s1"),
        ClaudeTurn(text=_ready_json(), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),
    ])
    clarifier = FakeClarifier(answers=["the x module"])

    RequirementsGatherer(client, clarifier, session_dir=session_dir).run("make x better")

    _, _, res_clarify, _ = client.sends[1]  # 2nd send is the answer to the question
    assert res_clarify == "s1"              # must resume the clarification session


def test_gatherer_raises_on_persistent_bad_json(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([ClaudeTurn(text="not json", session_id="s1")] * 5)
    clarifier = FakeClarifier(answers=[])
    with pytest.raises(ClaudeCliError, match="unparseable"):
        RequirementsGatherer(client, clarifier, session_dir=session_dir, max_parse_retries=2).run("vague")


def test_gatherer_raises_when_not_converging(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([ClaudeTurn(text=_clarify_json(), session_id="s1")] * 12)
    clarifier = FakeClarifier(answers=["a"] * 10)
    with pytest.raises(ClaudeCliError, match="did not converge"):
        RequirementsGatherer(client, clarifier, session_dir=session_dir, max_rounds=3).run("vague")


# ---------------------------------------------------------------------------
# RequirementsGatherer — existing requirements as baseline
# ---------------------------------------------------------------------------


def test_gatherer_includes_existing_requirements_in_seed(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([
        ClaudeTurn(text=_ready_json(), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),
    ])
    clarifier = FakeClarifier(answers=[])

    RequirementsGatherer(client, clarifier, session_dir=session_dir).run(
        "add a field", existing_requirements="## Overview\nold baseline"
    )

    seed_prompt, _, _, _ = client.sends[0]
    assert "old baseline" in seed_prompt
    assert "add a field" in seed_prompt


# ---------------------------------------------------------------------------
# RequirementsGatherer — resume
# ---------------------------------------------------------------------------


def test_gatherer_resume_rebuilds_context_from_prior_rounds(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    session = RequirementsSession(seed_text="build the api", status="in_progress")
    session.rounds.append(SessionRound(questions=["DB?"], answers="postgres", rationale="need DB"))
    save_session(session_dir, session)

    client = FakeClaudeClient([
        ClaudeTurn(text=_ready_json(), session_id="s_new"),
        ClaudeTurn(text=_MD_DOC, session_id="s_new2"),
    ])
    clarifier = FakeClarifier(answers=[])

    result = RequirementsGatherer(client, clarifier, session_dir=session_dir).resume()

    assert result.requirements_md == _MD_DOC
    seed_prompt, _, resume_id, _ = client.sends[0]
    assert "build the api" in seed_prompt
    assert "postgres" in seed_prompt
    assert resume_id is None  # fresh session, not a resume of the old session_id


def test_gatherer_resume_errors_when_no_session(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    client = FakeClaudeClient([])
    clarifier = FakeClarifier(answers=[])
    with pytest.raises(ClaudeCliError, match="No requirements session found"):
        RequirementsGatherer(client, clarifier, session_dir=session_dir).resume()


def test_gatherer_resume_errors_when_already_completed(tmp_path: Path) -> None:
    session_dir = tmp_path / ".orcostrator" / "sessions"
    session = RequirementsSession(seed_text="x", status="completed", requirements_md_path="requirements.md")
    save_session(session_dir, session)

    client = FakeClaudeClient([])
    clarifier = FakeClarifier(answers=[])
    with pytest.raises(ClaudeCliError, match="already completed"):
        RequirementsGatherer(client, clarifier, session_dir=session_dir).resume()


# ---------------------------------------------------------------------------
# Persistence helpers
# ---------------------------------------------------------------------------


def test_write_requirements_creates_file(tmp_path: Path) -> None:
    out = write_requirements(tmp_path / "requirements.md", "the requirements")
    assert out.exists()
    assert out.read_text(encoding="utf-8") == "the requirements"


# ---------------------------------------------------------------------------
# Graph end-to-end
# ---------------------------------------------------------------------------


def test_graph_normal_mode_persists_at_root(tmp_path: Path) -> None:
    client = FakeClaudeClient([
        ClaudeTurn(text=_ready_json(), session_id="s1"),
        ClaudeTurn(text=_MD_DOC, session_id="s2"),
    ])
    clarifier = FakeClarifier(answers=[])

    state = run_requirements_graph(client, clarifier, OrcostratorConfig(), tmp_path, "make x better")

    assert state["requirements_md"] == _MD_DOC
    written = Path(state["requirements_path"])
    assert written.exists()
    assert written == (tmp_path / "requirements.md").resolve()

    session = load_session((tmp_path / ".orcostrator" / "sessions").resolve())
    assert session is not None
    assert session.status == "completed"


def test_graph_continue_mode_resumes_session(tmp_path: Path) -> None:
    session_dir = (tmp_path / ".orcostrator" / "sessions").resolve()
    session = RequirementsSession(seed_text="build api", status="in_progress")
    session.rounds.append(SessionRound(questions=["Q?"], answers="A", rationale="r"))
    save_session(session_dir, session)

    client = FakeClaudeClient([
        ClaudeTurn(text=_ready_json(), session_id="s_new"),
        ClaudeTurn(text=_MD_DOC, session_id="s_final"),
    ])
    clarifier = FakeClarifier(answers=[])

    state = run_requirements_graph(
        client, clarifier, OrcostratorConfig(), tmp_path, "", continue_mode=True
    )

    assert state["requirements_md"] == _MD_DOC
    seed_prompt, _, _, _ = client.sends[0]
    assert "build api" in seed_prompt
    assert "A" in seed_prompt  # prior answer injected
