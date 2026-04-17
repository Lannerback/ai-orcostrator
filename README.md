# OrcoStrator

CLI-based orchestrator for AI-assisted software workflows: plan from `requirements.md` with a local Ollama model, review `plans/plan.md`, then generate a validated `plans/workflow.json`.

## Quick start

```bash
uv sync
# Ensure Ollama is running with your configured model (see `.orcostrator/config.yaml`).
uv run orcostrator plan
uv run orcostrator generate-workflow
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
