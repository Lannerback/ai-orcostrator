from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from orcostrator.config import OrcostratorConfig
from orcostrator.llm.claude_cli import ClaudeCliClient
from orcostrator.prompting.clarifier import Clarifier
from orcostrator.prompting.persistence import write_requirements
from orcostrator.prompting.requirements_gatherer import RequirementsGatherer

logger = logging.getLogger(__name__)


class RequirementsState(TypedDict, total=False):
    seed_text: str
    continue_mode: bool
    requirements_path: str
    existing_requirements: str | None
    session_dir: str
    requirements_md: str
    rationale: str | None
    rounds: int


def _load_existing(state: RequirementsState) -> RequirementsState:
    if state.get("continue_mode"):
        return {"existing_requirements": None}  # resume reads from session file
    path = Path(state["requirements_path"])
    existing = path.read_text(encoding="utf-8") if path.is_file() else None
    if existing:
        logger.info("Requirements: loaded existing document (%s chars) as baseline", len(existing))
    return {"existing_requirements": existing}


def _make_gather_node(client: ClaudeCliClient, clarifier: Clarifier):
    def gather(state: RequirementsState) -> RequirementsState:
        gatherer = RequirementsGatherer(
            client,
            clarifier,
            session_dir=Path(state["session_dir"]),
        )
        if state.get("continue_mode"):
            result = gatherer.resume()
        else:
            result = gatherer.run(
                state["seed_text"],
                existing_requirements=state.get("existing_requirements"),
            )
        return {
            "requirements_md": result.requirements_md,
            "rationale": result.rationale,
            "rounds": result.rounds,
        }

    return gather


def _persist(state: RequirementsState) -> RequirementsState:
    path = Path(state["requirements_path"])
    out = write_requirements(path, state["requirements_md"])
    # mark session completed
    from orcostrator.prompting.session import load_session, save_session
    session_dir = Path(state["session_dir"])
    session = load_session(session_dir)
    if session is not None:
        session.status = "completed"
        session.requirements_md_path = str(out)
        save_session(session_dir, session)
    return {"requirements_path": str(out)}


def _build_graph(client: ClaudeCliClient, clarifier: Clarifier) -> Any:
    graph = StateGraph(RequirementsState)
    graph.add_node("load_existing", _load_existing)
    graph.add_node("gather", _make_gather_node(client, clarifier))
    graph.add_node("persist", _persist)
    graph.add_edge(START, "load_existing")
    graph.add_edge("load_existing", "gather")
    graph.add_edge("gather", "persist")
    graph.add_edge("persist", END)
    return graph.compile()


def run_requirements_graph(
    client: ClaudeCliClient,
    clarifier: Clarifier,
    config: OrcostratorConfig,
    cwd: Path,
    initial_text: str,
    *,
    continue_mode: bool = False,
) -> RequirementsState:
    initial: RequirementsState = {
        "seed_text": initial_text,
        "continue_mode": continue_mode,
        "requirements_path": str(config.requirements_file(cwd)),
        "session_dir": str(config.sessions_directory(cwd)),
    }
    logger.info("Requirements: starting graph (continue_mode=%s)", continue_mode)
    result = _build_graph(client, clarifier).invoke(initial)
    logger.info("Requirements: graph completed")
    return result
