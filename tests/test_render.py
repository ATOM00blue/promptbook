"""Tests for rendering and role splitting."""

from __future__ import annotations

import pytest

from promptbook import Prompt
from promptbook.errors import MissingVariableError, RenderError
from promptbook.render import find_variables, split_roles


def test_render_single_user_message():
    p = Prompt.from_text("---\n---\nHello {{ name }}")
    msgs = p.render(name="World")
    assert len(msgs) == 1
    assert msgs[0].role == "user"
    assert msgs[0].content == "Hello World"


def test_render_with_roles():
    text = "---\n---\n{# system #}\nYou are helpful.\n{# user #}\nHi {{ who }}"
    p = Prompt.from_text(text)
    msgs = p.render(who="Sam")
    assert [m.role for m in msgs] == ["system", "user"]
    assert msgs[0].content == "You are helpful."
    assert msgs[1].content == "Hi Sam"


def test_render_applies_defaults():
    text = "---\ninput:\n  variables:\n    count: {default: 3}\n---\n{{ count }} items"
    p = Prompt.from_text(text)
    msgs = p.render()
    assert msgs[0].content == "3 items"


def test_render_missing_required_variable():
    text = "---\ninput:\n  variables:\n    text: {required: true}\n---\n{{ text }}"
    p = Prompt.from_text(text)
    with pytest.raises(MissingVariableError):
        p.render()


def test_render_strict_undefined_for_undeclared():
    p = Prompt.from_text("---\n---\n{{ missing }}")
    with pytest.raises(MissingVariableError):
        p.render()


def test_render_conditionals_and_filters():
    text = "---\n---\n{% if formal %}Dear{% else %}Hi{% endif %} {{ items | join(', ') }}"
    p = Prompt.from_text(text)
    assert p.render(formal=True, items=["a", "b"])[0].content == "Dear a, b"
    assert p.render(formal=False, items=["x"])[0].content == "Hi x"


def test_render_syntax_error():
    p = Prompt.from_text("---\n---\n{% if %}")
    with pytest.raises(RenderError):
        p.render()


def test_split_roles_no_markers():
    msgs = split_roles("just text")
    assert len(msgs) == 1
    assert msgs[0].role == "user"


def test_split_roles_preamble_becomes_system():
    text = "preamble\n{# user #}\nhello"
    msgs = split_roles(text)
    assert msgs[0].role == "system"
    assert msgs[0].content == "preamble"
    assert msgs[1].role == "user"


def test_split_roles_empty():
    assert split_roles("   ") == []


def test_render_text_single_user():
    p = Prompt.from_text("---\n---\nHello {{ name }}")
    assert p.render_text(name="X") == "Hello X"


def test_render_text_multi_role():
    text = "---\n---\n{# system #}\nS\n{# user #}\nU"
    p = Prompt.from_text(text)
    out = p.render_text()
    assert "<system>" in out and "<user>" in out


def test_find_variables():
    assert find_variables("{{ a }} {{ b }} {% if c %}{% endif %}") == ["a", "b", "c"]
