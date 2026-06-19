# Orcostrator Refactor — Claude-Code-driven Prompt Refinement Node

> Target repo: `/Users/adrianodaguanno/FAO/DSP/Projects/ai-orchestrator` (package `orcostrator`).
> NOTE: this Claude Code session was launched from the Flutter project, but all work below happens in the `ai-orchestrator` repo.

## Context

The current orchestrator is a LangGraph pipeline (`plan` → `generate-workflow` → `execute-workflow`) whose planning/generation nodes are driven by a **local Ollama** LLM (`llm/ollama.py`). The user is dropping local LLMs and rebuilding the pipeline so it is driven by **Claude Code directly (model `haiku`)** via the `claude` CLI.

The new pipeline begins with a **prompt-refinement node**: the user types a raw change request; this first node rewrites it into clear English, inspects the actual codebase to detect mismatches, and interactively asks the user for clarification whenever the request is **ambiguous**, **doesn't match the code**, or implies **risky changes**. When clarification converges, it writes the finalized prompt to `.prompts/` for the user to review. For now only this first node runs; downstream nodes are removed/commented so the capability can be tested in isolation.

Decisions locked with user:
- **Connection:** shell out to the `claude` CLI (`claude -p --model haiku --output-format json`, multi-turn via `--resume <session_id>`). Verified contract: `--model haiku` → `claude-haiku-4-5`; JSON output exposes `result` and `session_id`.
- **Entry UX:** new interactive `orcostrator prompt "<text>"` command.
- **Old code:** delete Ollama; gut the downstream Ollama-based graphs.

## Architecture (respects layering: presentation / service / IO; SRP; typed; facade)

### 1. LLM client — replace Ollama with Claude CLI facade
- **Delete** `src/orcostrator/llm/ollama.py`.
- **New** `src/orcostrator/llm/claude_cli.py`:
  - `@dataclass(frozen=True) ClaudeTurn(text: str, session_id: str)`.
  - `class ClaudeCliError(RuntimeError)`.
  - `class ClaudeCliClient` — facade over `subprocess.run`.
    - ctor: `model="haiku"`, `cwd: Path`, `allowed_tools=("Read","Grep","Glob")` (read-only code inspection), `timeout_s=600`.
    - `send(self, prompt: str, *, system: str | None = None, resume: str | None = None) -> ClaudeTurn` — builds argv: `claude -p <prompt> --model <model> --output-format json [--append-system-prompt <system>] [--resume <id>] --allowedTools <...>`, runs in `cwd`, parses JSON, raises `ClaudeCliError` on non-zero exit / `is_error` / missing `result`.
- **Rewrite** `src/orcostrator/llm/__init__.py` to export `ClaudeCliClient, ClaudeCliError, ClaudeTurn`.

### 2. Editable system prompt
- **New folder** `src/orcostrator/system_prompts/` with:
  - `prompt_refiner.md` — editable instructions: rewrite raw request into precise English; use Read/Grep/Glob to verify it matches the codebase; ask concise clarifying questions when ambiguous / mismatched / risky; respond **only** as a JSON object per the contract below.
  - `__init__.py` — `load_system_prompt(name: str) -> str` (mirrors existing `sys_prompt/__init__.py:load_sys_prompt`).

### 3. Prompting service package — `src/orcostrator/prompting/`
- `protocol.py` — the agent↔orchestrator JSON contract:
  - `@dataclass RefinerResponse(status: Literal["need_clarification","final"], questions: list[str], refined_prompt: str | None, rationale: str | None)`.
  - `parse_refiner_response(text: str) -> RefinerResponse` using a JSON-**object** extractor.
- `clarifier.py` — `Clarifier` Protocol + `ConsoleClarifier` (rich `Console` + `input()`); presents questions, returns the user's combined answers as text. Injectable for tests.
- `refiner.py` — `PromptRefiner` facade. `run(raw_prompt) -> RefinerResult(refined_prompt, rounds)`:
  1. first `client.send(raw_prompt, system=<refiner md>)`, parse;
  2. while `need_clarification` and `rounds < max_rounds`: `clarifier.ask(questions)` → `client.send(answers, resume=session_id)` → parse;
  3. on `final`, return refined prompt; guard with `max_rounds` (default 5) → `ClaudeCliError` if never converges.
- `persistence.py` — `write_refined_prompt(prompts_dir: Path, content: str) -> Path` writes `.prompts/<UTC-timestamp>.md` (creates dir).

### 4. Reuse: JSON object extraction
- Existing `workflow/json_clean.py` only extracts JSON **arrays**. **Add** `extract_first_json_object(text)` + `clean_llm_json_object(text)` there (same bracket-depth scanner, `{`/`}`), reused by `protocol.parse_refiner_response`.

### 5. Graph — `src/orcostrator/graphs/prompt_refine.py`
- `PromptRefineState(TypedDict, total=False)`: `raw_prompt, prompts_dir, refined_prompt, refined_path, rounds`.
- Nodes: `refine_prompt` (runs `PromptRefiner`) → `persist_prompt` (calls `write_refined_prompt`) → `END`.
- Downstream `plan` / `generate_workflow` nodes left as **commented-out stubs with edges**, per user request, so re-enabling later is a diff.
- `run_prompt_refine_graph(client, clarifier, config, cwd, raw_prompt) -> PromptRefineState`.
- **Rewrite** `graphs/__init__.py` to export only the new graph.
- **Delete** `graphs/plan.py`, `graphs/workflow_gen.py`.

### 6. Config — `src/orcostrator/config.py`
- Remove `ollama_base_url`, `ollama_model`.
- Add `claude_model: str = "haiku"`, `prompts_dir: str = ".prompts"`, `prompts_directory(cwd) -> Path`.
- Keep `planning` / `workflow` blocks (pure, reused when downstream is re-wired).

### 7. CLI — `src/orcostrator/cli.py` (presentation)
- Drop Ollama imports and the `plan` + `generate-workflow` commands (Ollama-dependent).
- Keep `execute-workflow` (Codex-based, no Ollama dep) for the future downstream step.
- **New** `prompt` command: `orcostrator prompt "<text>" [-v]` →
  builds `ClaudeCliClient(model=config.claude_model, cwd=cwd)` + `ConsoleClarifier()`, calls `run_prompt_refine_graph`, prints the refined prompt and the `.prompts/...md` path. Maps `ClaudeCliError`/`FileNotFoundError` to `typer.Exit(1)`.
- Update Typer help text (remove "local Ollama").

### 8. Packaging — `pyproject.toml`
- Remove `httpx` (only used by deleted `ollama.py`); drop `ollama` keyword; update description.

### 9. Tests
- **Delete** `tests/test_test_project_plan_regression.py` (tests the removed plan graph).
- **Edit** `tests/test_plan_quality.py`: remove the two `run_plan_graph` cases + Ollama/graph imports; keep the pure `analyze_oversplitting` / `should_refine_plan` tests.
- **New** `tests/test_prompt_refine.py` (no network — inject a `FakeClaudeClient` + `FakeClarifier`):
  - `parse_refiner_response` handles fenced/object JSON for both statuses.
  - `PromptRefiner.run` loops `need_clarification` → `final`, calls clarifier once, returns refined prompt.
  - `write_refined_prompt` creates `.prompts/` and a timestamped file.
  - graph end-to-end with stubs persists the file and returns `refined_prompt`.

## Agent JSON contract (in `prompt_refiner.md`)
```json
{ "status": "need_clarification", "questions": ["..."], "refined_prompt": null, "rationale": "why unclear/risky" }
```
```json
{ "status": "final", "questions": [], "refined_prompt": "the clean English prompt", "rationale": "assumptions made" }
```

## Verification
1. `cd /Users/adrianodaguanno/FAO/DSP/Projects/ai-orchestrator`
2. Lint: `uv run ruff check src tests` (fallback `uv run python -m py_compile` on changed files).
3. Tests: `uv run pytest` → green.
4. Manual e2e (real haiku): `uv run orcostrator prompt "make the planner faster" -v` from inside `tests/test-project/` → observe clarifying questions in the terminal, answer them, confirm a finalized prompt is printed and written to `tests/test-project/.prompts/<timestamp>.md`.

## Notes / tech debt to flag (not in scope now)
- `planning/`, `execution/` (Codex) modules retained but currently unwired — to be reconnected as later graph nodes.
- After approval, this plan will also be copied to `ai-orchestrator/.plans/` per project convention.
