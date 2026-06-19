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
    return _extract_first_balanced(text, "[", "]", "array")


def clean_llm_json_object(text: str) -> str:
    text = text.lstrip("﻿").strip()
    text = _strip_markdown_fences(text)
    text = text.strip()
    return extract_first_json_object(text)


def extract_first_json_object(text: str) -> str:
    return _extract_first_balanced(text, "{", "}", "object")


def _extract_first_balanced(text: str, open_ch: str, close_ch: str, label: str) -> str:
    start = text.find(open_ch)
    if start == -1:
        raise ValueError(f"No JSON {label} found in model output")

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
        elif ch == open_ch:
            depth += 1
        elif ch == close_ch:
            depth -= 1
            if depth == 0:
                return text[start : i + 1]
    raise ValueError(f"Unclosed JSON {label} in model output")
