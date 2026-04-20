from __future__ import annotations

import re
from dataclasses import dataclass


_DETAIL_HEADING_RE = re.compile(r"(?m)^##\s+Detailed Task Breakdown\s*$")
_HEADING_RE = re.compile(r"(?m)^##\s+")
_TASK_HEADER_RE = re.compile(r"(?m)^\s*(\d+)\.\s+\*\*(.+?)\*\*\s*$")
_IMPACT_LINE_RE = re.compile(r"(?m)^\s*-\s*Files/Directories Impacted:\s*(.*)$")
_BACKTICK_PATH_RE = re.compile(r"`([^`]+)`")
_PATH_TOKEN_RE = re.compile(r"(?:(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+/?)(?![A-Za-z0-9_.-])")
_OBJECTIVE_LINE_RE = re.compile(r"(?m)^(\s*-\s*Objective:\s*.*)$")


@dataclass(frozen=True)
class ParsedTask:
    title: str
    impacted: tuple[str, ...]
    body: str


def _extract_impacted_paths(task_block: str) -> tuple[str, ...]:
    m = _IMPACT_LINE_RE.search(task_block)
    if not m:
        return ()
    payload = m.group(1).strip()
    raw = [p.strip() for p in _BACKTICK_PATH_RE.findall(payload)]
    if not raw:
        raw = [p.strip() for p in _PATH_TOKEN_RE.findall(payload)]
    seen: set[str] = set()
    out: list[str] = []
    for p in raw:
        if not p or p in seen:
            continue
        seen.add(p)
        out.append(p)
    return tuple(out)


def _parse_tasks(detail_section: str) -> list[ParsedTask]:
    matches = list(_TASK_HEADER_RE.finditer(detail_section))
    tasks: list[ParsedTask] = []
    for idx, m in enumerate(matches):
        title = m.group(2).strip()
        start = m.end()
        end = matches[idx + 1].start() if idx + 1 < len(matches) else len(detail_section)
        body = detail_section[start:end].rstrip()
        impacted = _extract_impacted_paths(body)
        tasks.append(ParsedTask(title=title, impacted=impacted, body=body))
    return tasks


def _merge_task_group(tasks: list[ParsedTask]) -> ParsedTask:
    first = tasks[0]
    if len(tasks) == 1:
        return first
    combined_title = first.title
    if "(combined)" not in combined_title:
        combined_title = combined_title + " (combined)"
    includes = "; ".join(t.title for t in tasks[1:])
    body = first.body
    m = _OBJECTIVE_LINE_RE.search(body)
    if m:
        insert_at = m.end()
        body = body[:insert_at] + f"\n   - Includes: {includes}" + body[insert_at:]
    else:
        body = f"\n   - Includes: {includes}\n" + body
    return ParsedTask(title=combined_title, impacted=first.impacted, body=body.strip())


def merge_consecutive_tasks_by_impact(plan_md: str) -> tuple[str, bool]:
    m = _DETAIL_HEADING_RE.search(plan_md)
    if not m:
        return plan_md, False
    start = m.end()
    m2 = _HEADING_RE.search(plan_md, pos=start)
    end = m2.start() if m2 else len(plan_md)

    prefix = plan_md[:start]
    detail = plan_md[start:end]
    suffix = plan_md[end:]

    tasks = _parse_tasks(detail)
    if not tasks:
        return plan_md, False

    merged: list[ParsedTask] = []
    changed = False
    i = 0
    while i < len(tasks):
        j = i + 1
        group = [tasks[i]]
        while j < len(tasks) and tasks[i].impacted and tasks[j].impacted == tasks[i].impacted:
            group.append(tasks[j])
            j += 1
        if len(group) > 1:
            changed = True
        merged.append(_merge_task_group(group))
        i = j

    out_lines: list[str] = []
    for idx, t in enumerate(merged, start=1):
        out_lines.append("")
        out_lines.append(f"{idx}. **{t.title}**")
        if t.body:
            out_lines.append(t.body.rstrip())
        out_lines.append("")
    rebuilt = "\n".join(out_lines).rstrip() + "\n"
    return prefix + rebuilt + suffix, changed


def enforce_plan_quality(plan_md: str, *, max_rounds: int = 8) -> str:
    current = plan_md
    for _ in range(max_rounds):
        nxt, changed = merge_consecutive_tasks_by_impact(current)
        current = nxt
        if not changed:
            break
    return current

