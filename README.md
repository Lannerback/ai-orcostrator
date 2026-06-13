# OrcoStrator

CLI-based orchestrator for AI-assisted software workflows: plan from `requirements.md` with a local Ollama model, review `plans/plan.md`, then generate a validated `plans/workflow.json`.

## Quick start

```bash
uv sync
# Ensure Ollama is running with your configured model (see `.orcostrator/config.yaml`).
uv run orcostrator plan
uv run orcostrator generate-workflow
uv run orcostrator execute-workflow
```

## Install as a global tool (any project folder)

From this repository:

```bash
uv tool install --editable .
```

This puts `orcostrator` on your `PATH`. Run it from any project directory that has `requirements.md` and `.orcostrator/config.yaml` (or rely on defaults). Reinstall after local changes with `uv tool install --editable . --force`.

Use `orcostrator --help` or `orcostrator -h` to list commands; `orcostrator COMMAND --help` for command options.

## Configuration

Copy or edit [`.orcostrator/config.yaml`](.orcostrator/config.yaml) in your project root: `ollama_base_url`, `ollama_model`, `requirements_path`, `plans_dir`.

## Commands

OrcoStrator provides three main commands:

- `orcostrator plan`
  - Reads project requirements and generates `plans/plan.md` using the configured local Ollama model.
  - Options:
    - `--requirements`, `-r`: custom requirements file path.
    - `--verbose`, `-v`: show orchestrator progress logs.
- `orcostrator generate-workflow`
  - Reads the plan and generates a validated `plans/workflow.json`.
  - Retries generation up to 3 times if JSON/schema validation fails.
  - Options:
    - `--plan`, `-p`: custom plan file path.
    - `--verbose`, `-v`: show orchestrator progress logs.
- `orcostrator execute-workflow`
  - Executes workflow tasks via the LangGraph execution engine.
  - Agent/Codex tasks run through `codex exec`; shell/file/validation tasks run through their dedicated handlers.
  - Options:
    - `--workflow`, `-w`: custom workflow JSON path (default `plans/workflow.json`).
    - `--repo`, `-r`: repository root used as execution workspace (default current directory).
    - `--codex-arg`: repeatable flag to pass extra args to `codex exec` (replaces default `--full-auto` when provided).
    - `--task-id`, `-t`: execute only one specific task, ignoring all other tasks and dependencies.
    - `--verbose`, `-v`: show orchestrator progress logs.

Examples:

```bash
orcostrator plan
orcostrator plan --verbose
orcostrator plan --requirements docs/requirements_v2.md

orcostrator generate-workflow
orcostrator generate-workflow --verbose
orcostrator generate-workflow --plan plans/plan.md

orcostrator execute-workflow
orcostrator execute-workflow --verbose
orcostrator execute-workflow --workflow plans/workflow.json --repo .
orcostrator execute-workflow --task-id implement_auth
orcostrator execute-workflow --codex-arg --dangerously-bypass-approvals-and-sandbox
```

## How OrcoStrator Flow Works

The orchestrator runs in three phases:

1. Planning phase
   - Input: requirements markdown.
   - Output: `plans/plan.md`.
   - Goal: produce an implementation-oriented plan that can be converted into discrete tasks.

2. Workflow generation phase
   - Input: `plans/plan.md`.
   - Output: `plans/workflow.json`.
   - The generated JSON is validated against the workflow schema.
   - Task graph constraints are checked (unique `task_id`, valid dependencies, no cycles, allowed task types).

3. Execution phase
   - Input: validated workflow tasks.
   - Tasks are ordered topologically and executed sequentially.
   - Each task supports retries (`retry.max_attempts`), clamped by config `workflow.max_attempts`.
   - Each task can be validated (for example, `file_exists`).
   - On permanent failure, execution stops and a failure report is written under `execution_errors/`.

Single-task execution:

- If `--task-id` is provided to `execute-workflow`, OrcoStrator isolates and executes only that task.
- All other tasks are ignored.
- Dependencies are intentionally ignored for this mode, making it useful for targeted reruns and debugging.
