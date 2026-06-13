from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from orcostrator.config import OrcostratorConfig
from orcostrator.execution import (
    CodexInvocationError,
    PermanentTaskFailure,
    WorkflowExecutionError,
    WorkflowLoadError,
    run_workflow_execution,
)
from orcostrator.graphs.plan import run_plan_graph
from orcostrator.graphs.workflow_gen import run_workflow_graph
from orcostrator.llm.ollama import OllamaClient, OllamaError

app = typer.Typer(
    help=(
        "OrcoStrator — plan from requirements, generate workflow JSON (local Ollama), "
        "and execute validated workflows via LangGraph + Codex CLI. "
        "Run from the target project directory (uses ./requirements.md and ./.orcostrator/config.yaml)."
    ),
    rich_markup_mode="rich",
    context_settings={"help_option_names": ["--help", "-h"]},
    epilog=(
        "Commands: [bold]plan[/bold] (requirements → plans/plan.md), "
        "[bold]generate-workflow[/bold] (plan → plans/workflow.json), "
        "[bold]execute-workflow[/bold] (workflow.json → LangGraph + Codex). "
        "Use [bold]orcostrator COMMAND --help[/bold] for options."
    ),
)
console = Console()


@app.callback(invoke_without_command=True)
def _root(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit(0)


def _make_client(config: OrcostratorConfig) -> OllamaClient:
    return OllamaClient(config.ollama_base_url, config.ollama_model)


def _configure_logging(verbose: bool) -> None:
    level = logging.INFO if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s", force=True)


@app.command()
def plan(
    requirements: Annotated[
        Path | None,
        typer.Option("--requirements", "-r", help="Path to requirements file (default: from config)"),
    ] = None,
    granularity: Annotated[
        str | None,
        typer.Option(
            "--granularity",
            help="Planning task granularity: small, balanced, or large (overrides config for this run).",
        ),
    ] = None,
    refine: Annotated[
        str | None,
        typer.Option(
            "--refine",
            help="Plan refinement mode: auto, always, or never (overrides config for this run).",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Show orchestrator progress logs."),
    ] = False,
) -> None:
    """Read requirements and write plans/plan.md via the local LLM."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    req_path = (cwd / requirements).resolve() if requirements is not None else None
    client = _make_client(config)
    try:
        run_plan_graph(
            client,
            config,
            cwd,
            requirements_path=req_path,
            planning_granularity=granularity,
            planning_refine_mode=refine,
        )
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    except OllamaError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    out = config.plans_directory(cwd) / "plan.md"
    console.print(f"Wrote [bold]{out}[/bold]. Review it, then run [bold]orcostrator generate-workflow[/bold].")


@app.command("generate-workflow")
def generate_workflow(
    plan: Annotated[
        Path | None,
        typer.Option("--plan", "-p", help="Path to plan markdown (default: plans/plan.md)"),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Show orchestrator progress logs."),
    ] = False,
) -> None:
    """Generate plans/workflow.json from the reviewed plan (validated JSON, up to 3 LLM attempts)."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    plan_path = (cwd / plan).resolve() if plan is not None else None
    client = _make_client(config)
    try:
        state = run_workflow_graph(client, config, cwd, plan_path=plan_path)
    except FileNotFoundError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    except OllamaError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if state.get("parse_ok"):
        out = Path(state["workflow_out_path"])
        console.print(f"Wrote validated [bold]{out}[/bold].")
        return

    err = state.get("validation_errors") or "Validation failed."
    console.print("[red]Could not produce valid workflow JSON after 3 attempts.[/red]")
    console.print(err)
    raise typer.Exit(code=1)


@app.command("execute-workflow")
def execute_workflow(
    workflow: Annotated[
        Path | None,
        typer.Option(
            "--workflow",
            "-w",
            help="Path to workflow.json (default: plans/workflow.json under the current directory)",
        ),
    ] = None,
    repo: Annotated[
        Path | None,
        typer.Option("--repo", "-r", help="Repository root passed to Codex as workspace (default: cwd)"),
    ] = None,
    codex_arg: Annotated[
        list[str],
        typer.Option(
            "--codex-arg",
            help=(
                "Extra argv token(s) for `codex exec` after `-C <repo>` (repeat flag per token). "
                "If any are set, they replace the default `--full-auto`."
            ),
        ),
    ] = [],
    task_id: Annotated[
        str | None,
        typer.Option(
            "--task-id",
            "-t",
            help="Execute only this task_id, ignoring all other workflow tasks and dependencies",
        ),
    ] = None,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", help="Show orchestrator progress logs."),
    ] = False,
) -> None:
    """Execute a validated workflow.json sequentially via LangGraph (Codex CLI per task)."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    wf = (cwd / workflow).resolve() if workflow is not None else (cwd / "plans" / "workflow.json").resolve()
    root = (cwd / repo).resolve() if repo is not None else cwd.resolve()
    codex_exec_extra = codex_arg if codex_arg else None
    try:
        state = run_workflow_execution(
            wf,
            root,
            task_id=task_id,
            codex_exec_extra_args=codex_exec_extra,
        )
    except WorkflowLoadError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    except PermanentTaskFailure as exc:
        console.print(f"[red]Workflow stopped: {exc}[/red]")
        raise typer.Exit(code=1) from exc
    except CodexInvocationError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    except WorkflowExecutionError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    done = state.get("completed") or []
    console.print(f"[green]Workflow finished. Completed tasks ({len(done)}):[/green] {', '.join(done)}")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
