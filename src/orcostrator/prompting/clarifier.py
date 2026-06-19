from __future__ import annotations

from typing import Protocol

from rich.console import Console


class Clarifier(Protocol):
    """Collects answers to the refiner's clarifying questions from the developer."""

    def ask(self, questions: list[str]) -> str: ...


class ConsoleClarifier:
    """Terminal-based clarifier: prints questions, reads answers from stdin."""

    def __init__(self, console: Console | None = None) -> None:
        self._console = console or Console()

    def ask(self, questions: list[str]) -> str:
        self._console.print("\n[bold yellow]Clarification needed:[/bold yellow]")
        answers: list[str] = []
        for idx, question in enumerate(questions, start=1):
            self._console.print(f"  [cyan]{idx}.[/cyan] {question}")
            answer = input(f"  > answer {idx}: ").strip()
            answers.append(f"Q{idx}: {question}\nA{idx}: {answer}")
        return "\n\n".join(answers)
