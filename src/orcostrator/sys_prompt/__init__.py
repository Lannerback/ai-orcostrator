from __future__ import annotations

from pathlib import Path


def load_sys_prompt(filename: str) -> str:
    base = Path(__file__).resolve().parent
    path = base / filename
    if not path.is_file():
        raise FileNotFoundError(f"System prompt not found: {path}")
    return path.read_text(encoding="utf-8").strip()
