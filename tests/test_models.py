"""Tests for prompt parsing and the data models."""

from __future__ import annotations

import pytest

from promptbook import Prompt
from promptbook.errors import PromptParseError


def test_parse_frontmatter_and_body():
    text = "---\nmodel: openai/gpt-4o-mini\ndescription: hi\n---\nHello {{ name }}"
    p = Prompt.from_text(text, name="greet")
    assert p.model == "openai/gpt-4o-mini"
    assert p.provider == "openai"
    assert p.model_name == "gpt-4o-mini"
    assert p.description == "hi"
    assert "Hello {{ name }}" in p.body


def test_no_frontmatter():
    p = Prompt.from_text("just a body {{ x }}", name="raw")
    assert p.metadata == {}
    assert p.model == ""
    assert p.provider == ""
    assert p.body.strip() == "just a body {{ x }}"


def test_params_excludes_reserved_keys():
    text = "---\nmodel: openai/x\ndescription: d\ntemperature: 0.5\nmax_tokens: 100\n---\nbody"
    p = Prompt.from_text(text)
    assert p.params == {"temperature": 0.5, "max_tokens": 100}


def test_variable_specs():
    text = (
        "---\n"
        "model: openai/x\n"
        "input:\n"
        "  variables:\n"
        "    a:\n"
        "      required: true\n"
        "    b:\n"
        "      default: 5\n"
        "    c: 7\n"
        "---\n"
        "body {{ a }} {{ b }} {{ c }}"
    )
    p = Prompt.from_text(text)
    assert p.variables["a"].required is True
    assert p.variables["b"].default == 5
    assert p.variables["c"].default == 7  # shorthand


def test_tags_string_and_list():
    p1 = Prompt.from_text("---\ntags: [a, b]\n---\nx")
    assert p1.tags == ["a", "b"]
    p2 = Prompt.from_text("---\ntags: solo\n---\nx")
    assert p2.tags == ["solo"]


def test_invalid_yaml_frontmatter_raises():
    bad = "---\nmodel: [unclosed\n---\nbody"
    with pytest.raises(PromptParseError):
        Prompt.from_text(bad, name="bad")


def test_non_mapping_frontmatter_raises():
    bad = "---\n- just\n- a\n- list\n---\nbody"
    with pytest.raises(PromptParseError):
        Prompt.from_text(bad, name="bad")


def test_from_file(prompts_dir):
    p = Prompt.from_file(prompts_dir / "summarize.prompt")
    assert p.name == "summarize"
    assert p.model == "openai/gpt-4o-mini"
    assert "text" in p.variables


def test_from_file_missing():
    with pytest.raises(PromptParseError):
        Prompt.from_file("does/not/exist.prompt")


def test_merged_variables_applies_defaults():
    text = "---\ninput:\n  variables:\n    count: {default: 3}\n---\n{{ count }}"
    p = Prompt.from_text(text)
    assert p.merged_variables({}) == {"count": 3}
    assert p.merged_variables({"count": 9}) == {"count": 9}
