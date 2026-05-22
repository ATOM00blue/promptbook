"""Tests for providers, including graceful offline degradation."""

from __future__ import annotations

from unittest import mock

from promptbook import EchoProvider, Prompt
from promptbook.providers import (
    AnthropicProvider,
    OpenAIProvider,
    provider_available,
    resolve_provider,
)


def _prompt(model="openai/gpt-4o-mini"):
    return Prompt.from_text(f"---\nmodel: {model}\ntemperature: 0.2\n---\nHi {{{{ x }}}}")


def test_echo_provider_is_deterministic():
    p = _prompt()
    msgs = p.render(x="there")
    r1 = EchoProvider().complete(p, msgs)
    r2 = EchoProvider().complete(p, msgs)
    assert r1.dry_run is True
    assert r1.text == r2.text
    assert r1.provider == "echo"


def test_resolve_falls_back_to_echo_without_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    provider = resolve_provider("openai")
    assert isinstance(provider, EchoProvider)


def test_resolve_force_offline(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    provider = resolve_provider("openai", force_offline=True)
    assert isinstance(provider, EchoProvider)


def test_resolve_unknown_provider():
    assert isinstance(resolve_provider("nope"), EchoProvider)


def test_resolve_empty_provider():
    assert isinstance(resolve_provider(""), EchoProvider)


def test_resolve_real_openai_when_key_present(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    provider = resolve_provider("openai")
    assert isinstance(provider, OpenAIProvider)


def test_provider_available(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    assert provider_available("anthropic") is True
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert provider_available("anthropic") is False


def test_prompt_run_offline(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    p = _prompt()
    result = p.run(x="world")
    assert result.dry_run is True
    assert "echo" in result.provider


def test_openai_provider_mocked(monkeypatch):
    """OpenAIProvider.complete should call the SDK and parse the response."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    p = _prompt()
    msgs = p.render(x="hi")

    fake_message = mock.Mock()
    fake_message.content = "mocked reply"
    fake_choice = mock.Mock()
    fake_choice.message = fake_message
    fake_usage = mock.Mock()
    fake_usage.model_dump.return_value = {"total_tokens": 5}
    fake_response = mock.Mock()
    fake_response.choices = [fake_choice]
    fake_response.usage = fake_usage

    fake_client = mock.Mock()
    fake_client.chat.completions.create.return_value = fake_response

    fake_openai_module = mock.Mock()
    fake_openai_module.OpenAI.return_value = fake_client

    with mock.patch.dict("sys.modules", {"openai": fake_openai_module}):
        result = OpenAIProvider().complete(p, msgs)

    assert result.text == "mocked reply"
    assert result.provider == "openai"
    assert result.dry_run is False
    assert result.usage == {"total_tokens": 5}
    # Generation params were forwarded.
    _, kwargs = fake_client.chat.completions.create.call_args
    assert kwargs["model"] == "gpt-4o-mini"
    assert kwargs["temperature"] == 0.2


def test_anthropic_provider_mocked(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    p = Prompt.from_text(
        "---\nmodel: anthropic/claude-3-5-haiku-latest\nmax_tokens: 64\n---\n"
        "{# system #}\nBe brief.\n{# user #}\nHello {{ x }}"
    )
    msgs = p.render(x="there")

    fake_block = mock.Mock()
    fake_block.type = "text"
    fake_block.text = "bonjour"
    fake_response = mock.Mock()
    fake_response.content = [fake_block]
    fake_response.usage = None

    fake_client = mock.Mock()
    fake_client.messages.create.return_value = fake_response

    fake_anthropic = mock.Mock()
    fake_anthropic.Anthropic.return_value = fake_client

    with mock.patch.dict("sys.modules", {"anthropic": fake_anthropic}):
        result = AnthropicProvider().complete(p, msgs)

    assert result.text == "bonjour"
    assert result.provider == "anthropic"
    # System split out of the messages list.
    _, kwargs = fake_client.messages.create.call_args
    assert kwargs["system"] == "Be brief."
    assert all(m["role"] != "system" for m in kwargs["messages"])
    assert kwargs["max_tokens"] == 64
