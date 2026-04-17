from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from orcostrator.config import OrcostratorConfig
from orcostrator.graphs.plan import run_plan_graph
from orcostrator.graphs.workflow_gen import run_workflow_graph
from orcostrator.llm.ollama import OllamaClient, OllamaError

app = typer.Typer(
    help=(
        "OrcoStrator — plan from requirements and generate workflow JSON (local Ollama). "
        "Run from the target project directory (uses ./requirements.md and ./.orcostrator/config.yaml)."
    ),
    rich_markup_mode="rich",
    context_settings={"help_option_names": ["--help", "-h"]},
    epilog=(
        "Commands: [bold]plan[/bold] (requirements → plans/plan.md), "
        "[bold]generate-workflow[/bold] (plan → plans/workflow.json). "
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


@app.command()
def plan(
    requirements: Annotated[
        Path | None,
        typer.Option("--requirements", "-r", help="Path to requirements file (default: from config)"),
    ] = None,
) -> None:
    """Read requirements and write plans/plan.md via the local LLM."""
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    req_path = (cwd / requirements).resolve() if requirements is not None else None
    client = _make_client(config)
    try:
        run_plan_graph(client, config, cwd, requirements_path=req_path)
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
) -> None:
    """Generate plans/workflow.json from the reviewed plan (validated JSON, up to 3 LLM attempts)."""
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


def main() -> None:
    app()


if __name__ == "__main__":
    main()
