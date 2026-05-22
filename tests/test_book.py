"""Tests for PromptBook discovery and lookup."""

from __future__ import annotations

import pytest

from promptbook import PromptBook
from promptbook.errors import PromptNotFoundError


def test_names_discovers_nested(prompts_dir):
    book = PromptBook(prompts_dir)
    names = book.names()
    assert "summarize" in names
    assert "plain" in names
    assert "support/nested" in names


def test_len_and_iter(prompts_dir):
    book = PromptBook(prompts_dir)
    assert len(book) == 3
    assert {p.name for p in book} == {"summarize", "plain", "support/nested"}


def test_get_by_relative_path(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("support/nested")
    assert p.name == "support/nested"


def test_get_by_bare_stem(prompts_dir):
    book = PromptBook(prompts_dir)
    p = book.get("nested")
    assert p.name == "support/nested"


def test_get_with_suffix(prompts_dir):
    book = PromptBook(prompts_dir)
    assert book.get("summarize.prompt").name == "summarize"


def test_get_missing_raises(prompts_dir):
    book = PromptBook(prompts_dir)
    with pytest.raises(PromptNotFoundError):
        book.get("nope")


def test_contains(prompts_dir):
    book = PromptBook(prompts_dir)
    assert "summarize" in book
    assert "nope" not in book


def test_empty_directory(tmp_path):
    book = PromptBook(tmp_path / "missing")
    assert book.names() == []
    assert len(book) == 0


def test_ambiguous_stem(tmp_path):
    d = tmp_path / "p"
    (d / "x").mkdir(parents=True)
    (d / "y").mkdir(parents=True)
    (d / "x" / "dup.prompt").write_text("---\n---\na", encoding="utf-8")
    (d / "y" / "dup.prompt").write_text("---\n---\nb", encoding="utf-8")
    book = PromptBook(d)
    with pytest.raises(PromptNotFoundError):
        book.get("dup")
    # but the full path resolves fine
    assert book.get("x/dup").name == "x/dup"
