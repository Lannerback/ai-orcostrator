from __future__ import annotations

import re


_FENCE_LINE = re.compile(r"^```(?:json)?\s*$", re.IGNORECASE)


def clean_llm_json(text: str) -> str:
    text = text.lstrip("\ufeff").strip()
    text = _strip_markdown_fences(text)
    text = text.strip()
    return extract_first_json_array(text)


def _strip_markdown_fences(text: str) -> str:
    lines = text.splitlines()
    out = [line for line in lines if not _FENCE_LINE.match(line.strip())]
    joined = "\n".join(out).strip()
    return joined if joined else text.strip()


def extract_first_json_array(text: str) -> str:
    start = text.find("[")
    if start == -1:
        raise ValueError("No JSON array found in model output")

    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise ValueError("Unclosed JSON array in model output")
