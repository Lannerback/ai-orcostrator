from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable


_TASK_HEADER_RE = re.compile(r"(?m)^(\d+)\.\s+\*\*(.+?)\*\*\s*$")
_IMPACT_LINE_RE = re.compile(r"(?m)^\s*-\s*Files/Directories Impacted:\s*(.*)$")
_BACKTICK_PATH_RE = re.compile(r"`([^`]+)`")


@dataclass(frozen=True)
class OversplittingMetrics:
    total_tasks: int
    file_references: dict[str, list[int]]
    consecutive_same_impacts: int


@dataclass(frozen=True)
class OversplittingResult:
    should_refine: bool
    metrics: OversplittingMetrics
    reasons: list[str]


def _iter_task_blocks(plan_md: str) -> Iterable[tuple[int, str]]:
    matches = list(_TASK_HEADER_RE.finditer(plan_md))
    for idx, m in enumerate(matches):
        task_num = int(m.group(1))
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(plan_md)
        yield task_num, plan_md[start:end]


def _extract_impacted_paths(task_block: str) -> list[str]:
    m = _IMPACT_LINE_RE.search(task_block)
    if not m:
        return []
    payload = m.group(1).strip()
    paths = [p.strip() for p in _BACKTICK_PATH_RE.findall(payload)]
    # De-dupe while preserving order.
    seen: set[str] = set()
    out: list[str] = []
    for p in paths:
        if not p or p in seen:
            continue
        seen.add(p)
        out.append(p)
    return out


def analyze_oversplitting(plan_md: str) -> OversplittingMetrics:
    task_nums: list[int] = []
    impacts_per_task: list[tuple[int, tuple[str, ...]]] = []
    file_to_tasks: dict[str, list[int]] = {}

    for task_num, block in _iter_task_blocks(plan_md):
        task_nums.append(task_num)
        impacted = tuple(_extract_impacted_paths(block))
        impacts_per_task.append((task_num, impacted))
        for p in impacted:
            file_to_tasks.setdefault(p, []).append(task_num)

    consecutive_same = 0
    for i in range(len(impacts_per_task) - 1):
        _, a = impacts_per_task[i]
        _, b = impacts_per_task[i + 1]
        if a and a == b:
            consecutive_same += 1

    return OversplittingMetrics(
        total_tasks=len(task_nums),
        file_references=file_to_tasks,
        consecutive_same_impacts=consecutive_same,
    )


def should_refine_plan(
    plan_md: str,
    *,
    max_task_count: int = 12,
    repeated_file_threshold: int = 3,
    consecutive_same_threshold: int = 2,
) -> OversplittingResult:
    metrics = analyze_oversplitting(plan_md)
    reasons: list[str] = []

    if metrics.total_tasks > max_task_count:
        reasons.append(f"total_tasks>{max_task_count} (got {metrics.total_tasks})")

    repeated_files = {
        p: nums
        for p, nums in metrics.file_references.items()
        if not p.endswith("/") and len(nums) >= repeated_file_threshold
    }
    if repeated_files:
        examples = ", ".join(f"{p} in {nums}" for p, nums in sorted(repeated_files.items()))
        reasons.append(f"repeated_files>={repeated_file_threshold}: {examples}")

    if metrics.consecutive_same_impacts >= consecutive_same_threshold:
        reasons.append(
            f"consecutive_same_impacts>={consecutive_same_threshold} (got {metrics.consecutive_same_impacts})"
        )

    return OversplittingResult(should_refine=bool(reasons), metrics=metrics, reasons=reasons)
