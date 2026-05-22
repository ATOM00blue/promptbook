"""Tests for snapshots and diffing."""

from __future__ import annotations

from promptbook import PromptBook
from promptbook.diffing import is_different, unified_diff
from promptbook.snapshots import (
    compare_snapshot,
    load_snapshot,
    snapshot_variables,
    write_snapshot,
)


def test_unified_diff_identical():
    assert unified_diff("a\nb", "a\nb") == ""


def test_unified_diff_changes():
    d = unified_diff("a\nb\n", "a\nc\n", "old", "new")
    assert "-b" in d
    assert "+c" in d
    assert is_different("a", "b")


def test_snapshot_roundtrip(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("summarize")
    variables = {"text": "hello world", "count": 2}
    msgs = p.render(**variables)
    path = write_snapshot(prompts_dir, p, variables, msgs)
    assert path.is_file()

    stored = load_snapshot(prompts_dir, "summarize")
    assert stored["name"] == "summarize"
    assert stored["variables"] == variables
    assert snapshot_variables(prompts_dir, "summarize") == variables


def test_compare_snapshot_match(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("summarize")
    variables = {"text": "x", "count": 1}
    msgs = p.render(**variables)
    write_snapshot(prompts_dir, p, variables, msgs)

    result = compare_snapshot(prompts_dir, p, p.render(**variables))
    assert result.ok
    assert result.status == "match"


def test_compare_snapshot_mismatch(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("summarize")
    write_snapshot(prompts_dir, p, {"text": "x", "count": 1}, p.render(text="x", count=1))

    result = compare_snapshot(prompts_dir, p, p.render(text="DIFFERENT", count=1))
    assert not result.ok
    assert result.status == "mismatch"
    assert result.diff


def test_compare_snapshot_missing(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("plain")
    result = compare_snapshot(prompts_dir, p, p.render(name="x"))
    assert result.status == "missing"


def test_snapshot_nested_name(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("support/nested")
    write_snapshot(prompts_dir, p, {"who": "x"}, p.render(who="x"))
    # nested name should be sanitized in the filename but loadable by name
    assert load_snapshot(prompts_dir, "support/nested") is not None
