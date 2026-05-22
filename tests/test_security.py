"""Regression tests for the security fixes (SSTI sandbox, path traversal, timeouts)."""

from __future__ import annotations

from unittest import mock

import pytest

from promptbook import EchoProvider, Prompt, PromptBook
from promptbook.errors import PromptNotFoundError, RenderError
from promptbook.providers import (
    DEFAULT_TIMEOUT,
    AnthropicProvider,
    OpenAIProvider,
    _request_timeout,
)

# --------------------------------------------------------------------------- #
# SSTI / Jinja2 sandbox
# --------------------------------------------------------------------------- #
SSTI_PAYLOADS = [
    '{{ cycler.__init__.__globals__.os.popen("echo PWNED").read() }}',
    "{{ ''.__class__.__mro__[1].__subclasses__() }}",
    "{{ self.__init__.__globals__ }}",
    "{{ ().__class__.__bases__ }}",
    "{{ request.__class__ }}",
]


@pytest.mark.parametrize("payload", SSTI_PAYLOADS)
def test_ssti_payloads_are_blocked(payload):
    """A malicious template must not reach Python internals / execute code."""
    p = Prompt.from_text(f"---\n---\n{payload}")
    with pytest.raises(RenderError):
        p.render()


def test_ssti_does_not_execute_os_command():
    """The canonical RCE gadget must raise instead of returning command output."""
    p = Prompt.from_text(
        '---\n---\n{{ cycler.__init__.__globals__.os.popen("echo PWNED").read() }}'
    )
    with pytest.raises(RenderError):
        p.render()


def test_benign_templates_still_render():
    """The sandbox must not break ordinary templating features."""
    p = Prompt.from_text(
        "---\n---\n{% if formal %}Dear{% else %}Hi{% endif %} {{ items | join(', ') }}"
    )
    assert p.render(formal=True, items=["a", "b"])[0].content == "Dear a, b"


def test_variable_values_cannot_escape_sandbox():
    """Even attacker-controlled *variable values* cannot be used to break out."""
    # Accessing a dunder attribute of a supplied value is blocked by the sandbox.
    p = Prompt.from_text("---\n---\n{{ obj.__class__ }}")
    with pytest.raises(RenderError):
        p.render(obj="x")


# --------------------------------------------------------------------------- #
# Path traversal in prompt lookup
# --------------------------------------------------------------------------- #
def _make_book(tmp_path):
    prompts = tmp_path / "prompts"
    prompts.mkdir()
    (prompts / "ok.prompt").write_text("---\n---\nok", encoding="utf-8")
    # A secret file sitting OUTSIDE the book root.
    (tmp_path / "secret.prompt").write_text("---\n---\nSECRET", encoding="utf-8")
    return PromptBook(prompts), tmp_path


def test_traversal_relative_is_blocked(tmp_path):
    book, _ = _make_book(tmp_path)
    with pytest.raises(PromptNotFoundError):
        book.get("../secret")


def test_traversal_deep_relative_is_blocked(tmp_path):
    book, _ = _make_book(tmp_path)
    with pytest.raises(PromptNotFoundError):
        book.get("../../etc/passwd")


def test_traversal_backslash_is_blocked(tmp_path):
    book, _ = _make_book(tmp_path)
    with pytest.raises(PromptNotFoundError):
        book.get("..\\secret")


def test_absolute_path_name_is_blocked(tmp_path):
    book, root = _make_book(tmp_path)
    abs_name = str((root / "secret").resolve())
    with pytest.raises(PromptNotFoundError):
        book.get(abs_name)


def test_legitimate_lookup_still_works(tmp_path):
    book, _ = _make_book(tmp_path)
    assert book.get("ok").body.strip() == "ok"


def test_traversal_does_not_leak_secret_content(tmp_path):
    """Confirm the secret is never returned, regardless of the error type."""
    book, _ = _make_book(tmp_path)
    for bad in ("../secret", "..\\secret", "../../secret"):
        with pytest.raises(PromptNotFoundError):
            book.get(bad)


# --------------------------------------------------------------------------- #
# Network timeouts
# --------------------------------------------------------------------------- #
def test_default_timeout(monkeypatch):
    monkeypatch.delenv("PROMPTBOOK_TIMEOUT", raising=False)
    assert _request_timeout() == DEFAULT_TIMEOUT


def test_timeout_override(monkeypatch):
    monkeypatch.setenv("PROMPTBOOK_TIMEOUT", "5")
    assert _request_timeout() == 5.0


def test_timeout_invalid_falls_back(monkeypatch):
    monkeypatch.setenv("PROMPTBOOK_TIMEOUT", "not-a-number")
    assert _request_timeout() == DEFAULT_TIMEOUT


def test_timeout_nonpositive_falls_back(monkeypatch):
    monkeypatch.setenv("PROMPTBOOK_TIMEOUT", "0")
    assert _request_timeout() == DEFAULT_TIMEOUT


def test_openai_client_receives_timeout(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    monkeypatch.setenv("PROMPTBOOK_TIMEOUT", "7")
    p = Prompt.from_text("---\nmodel: openai/gpt-4o-mini\n---\nHi {{ x }}")
    msgs = p.render(x="there")

    fake_message = mock.Mock()
    fake_message.content = "ok"
    fake_choice = mock.Mock()
    fake_choice.message = fake_message
    fake_response = mock.Mock()
    fake_response.choices = [fake_choice]
    fake_response.usage = None
    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = fake_response
    fake_openai_module = mock.Mock()
    fake_openai_module.OpenAI.return_value = fake_client

    with mock.patch.dict("sys.modules", {"openai": fake_openai_module}):
        OpenAIProvider().complete(p, msgs)

    _, kwargs = fake_openai_module.OpenAI.call_args
    assert kwargs["timeout"] == 7.0


def test_anthropic_client_receives_timeout(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("PROMPTBOOK_TIMEOUT", "9")
    p = Prompt.from_text(
        "---\nmodel: anthropic/claude-3-5-haiku-latest\n---\nHello {{ x }}"
    )
    msgs = p.render(x="there")

    fake_block = mock.Mock()
    fake_block.type = "text"
    fake_block.text = "hi"
    fake_response = mock.Mock()
    fake_response.content = [fake_block]
    fake_response.usage = None
    fake_client = mock.Mock()
    fake_client.messages.create.return_value = fake_response
    fake_anthropic = mock.Mock()
    fake_anthropic.Anthropic.return_value = fake_client

    with mock.patch.dict("sys.modules", {"anthropic": fake_anthropic}):
        AnthropicProvider().complete(p, msgs)

    _, kwargs = fake_anthropic.Anthropic.call_args
    assert kwargs["timeout"] == 9.0


# --------------------------------------------------------------------------- #
# Sanity: EchoProvider never makes a network call and is safe with hostile names
# --------------------------------------------------------------------------- #
def test_echo_provider_handles_arbitrary_prompt_name():
    p = Prompt.from_text("---\n---\nhello {{ x }}", name="../../weird")
    msgs = p.render(x="world")
    result = EchoProvider().complete(p, msgs)
    assert result.dry_run is True
