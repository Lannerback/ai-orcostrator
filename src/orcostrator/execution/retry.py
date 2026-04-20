from __future__ import annotations

from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def run_with_max_attempts(
    max_attempts: int,
    attempt_fn: Callable[[int], tuple[bool, T]],
) -> tuple[bool, T, int]:
    if max_attempts < 1:
        raise ValueError("max_attempts must be at least 1")
    last: T | None = None
    for attempt in range(1, max_attempts + 1):
        ok, payload = attempt_fn(attempt)
        last = payload
        if ok:
            return True, payload, attempt
    assert last is not None
    return False, last, max_attempts
