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
from orcostrator.graphs.requirements import run_requirements_graph
from orcostrator.graphs.workflow_gen import run_workflow_gen_graph
from orcostrator.llm.claude_cli import ClaudeCliClient, ClaudeCliError
from orcostrator.llm.provider import ClaudeTextLLM
from orcostrator.llm.registry import AgentRegistry, AgentRegistryError
from orcostrator.prompting.clarifier import ConsoleClarifier
from orcostrator.workflow.schema import WorkflowParseError

app = typer.Typer(
    help=(
        "OrcoStrator — drive an AI development pipeline: gather requirements, plan them, generate a "
        "reviewable workflow, then execute it. Run from the target project directory "
        "(uses ./.orcostrator/config.yaml if present)."
    ),
    rich_markup_mode="rich",
    context_settings={"help_option_names": ["--help", "-h"]},
    epilog=(
        "Pipeline: [bold]requirements[/bold] → [bold]plan[/bold] → [bold]workflow[/bold] → "
        "[bold]execute-workflow[/bold]. [bold]build[/bold] runs requirements→plan→workflow in one shot. "
        "Use [bold]orcostrator COMMAND --help[/bold] for options."
    ),
)
console = Console()


@app.callback(invoke_without_command=True)
def _root(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        typer.echo(ctx.get_help())
        raise typer.Exit(0)


def _configure_logging(verbose: bool) -> None:
    level = logging.INFO if verbose else logging.WARNING
    logging.basicConfig(level=level, format="%(levelname)s %(name)s: %(message)s", force=True)


def _text_llm(cwd: Path, model: str) -> ClaudeTextLLM:
    return ClaudeTextLLM(ClaudeCliClient(cwd=cwd, model=model))


def _resolve_requirements(config: OrcostratorConfig, cwd: Path, requirements_path: Path | None) -> str:
    path = (cwd / requirements_path).resolve() if requirements_path else config.requirements_file(cwd)
    if not path.is_file():
        console.print(
            f"[red]Requirements not found: {path}. Run `orcostrator requirements \"<request>\"` first.[/red]"
        )
        raise typer.Exit(code=1)
    console.print(f"Using requirements: [bold]{path}[/bold]")
    return path.read_text(encoding="utf-8")


def _do_requirements(
    config: OrcostratorConfig, cwd: Path, text: str, *, continue_mode: bool = False
) -> str:
    client = ClaudeCliClient(cwd=cwd, model=config.models.requirements)
    clarifier = ConsoleClarifier(console=console)
    state = run_requirements_graph(client, clarifier, config, cwd, text, continue_mode=continue_mode)
    document = state.get("requirements_md", "")
    out = state.get("requirements_path")
    if out:
        console.print(f"\n[green]Requirements written to[/green] [bold]{out}[/bold]")
    return document


def _do_plan(config: OrcostratorConfig, cwd: Path, requirements: str, user_prompt: str) -> str:
    llm = _text_llm(cwd, config.models.plan)
    state = run_plan_graph(llm, config, cwd, requirements, user_prompt)
    plan_path = state.get("plan_path")
    test_path = state.get("test_path")
    if plan_path:
        console.print(f"[green]Plan written to[/green] [bold]{plan_path}[/bold]")
    if test_path:
        console.print(f"[green]TEST.md written to[/green] [bold]{test_path}[/bold]")
    return state.get("plan_md", "")


def _do_workflow(config: OrcostratorConfig, cwd: Path, plan_md: str) -> str:
    llm = _text_llm(cwd, config.models.workflow)
    registry = AgentRegistry.load(cwd)
    state = run_workflow_gen_graph(llm, config, registry, cwd, plan_md)
    wf_path = state.get("workflow_path")
    if wf_path:
        console.print(f"[green]Workflow written to[/green] [bold]{wf_path}[/bold]. Review before executing.")
    return wf_path or ""


@app.command()
def requirements(
    text: Annotated[
        str | None,
        typer.Argument(help="Your initial thoughts/needs. Required unless --continue is used."),
    ] = None,
    continue_session: Annotated[
        bool,
        typer.Option("--continue", "-c", help="Resume an interrupted requirements session from .orcostrator/sessions/."),
    ] = False,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Show progress logs.")] = False,
) -> None:
    """Gather requirements interactively into requirements.md. Use --continue to resume an interrupted session."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    if not continue_session and text is None:
        console.print("[red]Provide your initial request as an argument, or use --continue to resume.[/red]")
        raise typer.Exit(code=1)
    try:
        document = _do_requirements(config, cwd, text or "", continue_mode=continue_session)
    except ClaudeCliError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print("\n[bold green]Requirements:[/bold green]\n")
    console.print(document)


@app.command()
def plan(
    prompt: Annotated[
        str,
        typer.Argument(help="What to plan in this iteration. Combined with requirements.md."),
    ],
    requirements_file: Annotated[
        Path | None,
        typer.Option("--requirements", "-r", help="Requirements file (default: requirements.md in project root)."),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Show progress logs.")] = False,
) -> None:
    """Generate a structured plan.md (+ TEST.md) from requirements.md plus a user request."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    document = _resolve_requirements(config, cwd, requirements_file)
    try:
        _do_plan(config, cwd, document, prompt)
    except ClaudeCliError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


@app.command()
def workflow(
    plan_file: Annotated[
        Path | None,
        typer.Option("--plan", help="Plan file to compile (default: plans/plan.md)."),
    ] = None,
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Show progress logs.")] = False,
) -> None:
    """Compile plans/plan.md into a reviewable plans/workflow.json."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    path = (cwd / plan_file).resolve() if plan_file else config.plans_directory(cwd) / "plan.md"
    if not path.is_file():
        console.print(f"[red]Plan not found: {path}. Run `orcostrator plan` first.[/red]")
        raise typer.Exit(code=1)
    plan_md = path.read_text(encoding="utf-8")
    try:
        _do_workflow(config, cwd, plan_md)
    except (ClaudeCliError, WorkflowParseError, AgentRegistryError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


@app.command()
def build(
    text: Annotated[str, typer.Argument(help="Your initial change request (seeds requirements and the plan).")],
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Show progress logs.")] = False,
) -> None:
    """Run the full generation pipeline: requirements → plan → workflow (stops before execution for review)."""
    _configure_logging(verbose)
    cwd = Path.cwd()
    config = OrcostratorConfig.load(cwd)
    try:
        document = _do_requirements(config, cwd, text)
        plan_md = _do_plan(config, cwd, document, text)
        _do_workflow(config, cwd, plan_md)
    except (ClaudeCliError, WorkflowParseError, AgentRegistryError) as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print("\n[bold green]Pipeline complete.[/bold green] Review plans/ then run `orcostrator execute-workflow`.")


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
    verbose: Annotated[bool, typer.Option("--verbose", "-v", help="Show orchestrator progress logs.")] = False,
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
