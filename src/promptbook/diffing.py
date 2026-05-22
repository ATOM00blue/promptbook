"""Unified-diff helpers for comparing prompts and rendered output."""

from __future__ import annotations

import difflib
from typing import List


def unified_diff(
    a: str,
    b: str,
    a_label: str = "a",
    b_label: str = "b",
    context: int = 3,
) -> str:
    """Return a unified diff between two strings (empty string if identical)."""
    a_lines = a.splitlines(keepends=True)
    b_lines = b.splitlines(keepends=True)
    if a_lines and not a_lines[-1].endswith("\n"):
        a_lines[-1] += "\n"
    if b_lines and not b_lines[-1].endswith("\n"):
        b_lines[-1] += "\n"
    diff = difflib.unified_diff(
        a_lines,
        b_lines,
        fromfile=a_label,
        tofile=b_label,
        n=context,
    )
    return "".join(diff)


def diff_lines(a: str, b: str, a_label: str = "a", b_label: str = "b") -> List[str]:
    """Return unified diff as a list of lines (without trailing newlines)."""
    return unified_diff(a, b, a_label, b_label).splitlines()


def is_different(a: str, b: str) -> bool:
    return a != b
