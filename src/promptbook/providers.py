"""Provider abstraction with graceful offline degradation.

Provider SDKs are imported lazily. When an SDK is unavailable or the relevant
API key is missing, calls fall back to :class:`EchoProvider`, which returns a
deterministic stub marked ``dry_run=True``. This keeps promptbook usable and
testable entirely offline.
"""

from __future__ import annotations

import hashlib
import os
from typing import TYPE_CHECKING, List, Optional, Protocol, runtime_checkable

from .errors import ProviderError
from .models import Message, RunResult

if TYPE_CHECKING:  # pragma: no cover
    from .models import Prompt

# Map provider name -> environment variable holding its API key.
API_KEY_ENV = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
}

# Default request timeout (seconds) for live provider calls, overridable via the
# ``PROMPTBOOK_TIMEOUT`` environment variable. Bounds hangs from a slow/stuck
# provider so CLI runs and scripts cannot block indefinitely.
DEFAULT_TIMEOUT = 60.0


def _request_timeout() -> float:
    raw = os.environ.get("PROMPTBOOK_TIMEOUT")
    if not raw:
        return DEFAULT_TIMEOUT
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT
    return value if value > 0 else DEFAULT_TIMEOUT


@runtime_checkable
class Provider(Protocol):
    """Anything that can turn a prompt + messages into a :class:`RunResult`."""

    name: str

    def complete(self, prompt: Prompt, messages: List[Message]) -> RunResult: ...


def _gen_params(prompt: Prompt) -> dict:
    """Extract generation params understood by chat-completion APIs."""
    allowed = {
        "temperature",
        "max_tokens",
        "top_p",
        "stop",
        "presence_penalty",
        "frequency_penalty",
        "seed",
    }
    return {k: v for k, v in prompt.params.items() if k in allowed and v is not None}


class EchoProvider:
    """Offline, deterministic provider. Never makes a network call.

    Useful for local development, CI, and tests. The response is a short,
    stable digest of the rendered messages so snapshots are reproducible.
    """

    name = "echo"

    def __init__(self, reason: str = "offline"):
        self.reason = reason

    def complete(self, prompt: Prompt, messages: List[Message]) -> RunResult:
        joined = "\n".join(f"{m.role}: {m.content}" for m in messages)
        digest = hashlib.sha256(joined.encode("utf-8")).hexdigest()[:8]
        last_user = next((m.content for m in reversed(messages) if m.role == "user"), "")
        preview = last_user.strip().splitlines()[0] if last_user.strip() else ""
        if len(preview) > 80:
            preview = preview[:77] + "..."
        text = (
            f"[promptbook echo:{digest}] dry run for '{prompt.name}' "
            f"({len(messages)} message(s)). No API call was made ({self.reason}). "
            f"First user line: {preview!r}"
        )
        return RunResult(
            text=text,
            model=prompt.model or "echo",
            provider="echo",
            messages=messages,
            dry_run=True,
            usage={"prompt_tokens": 0, "completion_tokens": 0},
        )


class OpenAIProvider:
    """Calls the OpenAI Chat Completions API. Requires the ``openai`` package."""

    name = "openai"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")

    def complete(self, prompt: Prompt, messages: List[Message]) -> RunResult:
        try:
            from openai import OpenAI  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on env
            raise ProviderError(
                "The 'openai' package is required. Install with: pip install openai"
            ) from exc

        client = OpenAI(api_key=self.api_key, timeout=_request_timeout())
        try:
            response = client.chat.completions.create(
                model=prompt.model_name,
                messages=[m.to_dict() for m in messages],
                **_gen_params(prompt),
            )
        except Exception as exc:  # pragma: no cover - network path
            raise ProviderError(f"OpenAI request failed: {exc}") from exc

        choice = response.choices[0]
        usage = getattr(response, "usage", None)
        return RunResult(
            text=choice.message.content or "",
            model=prompt.model_name,
            provider="openai",
            messages=messages,
            dry_run=False,
            raw=response,
            usage=usage.model_dump() if usage and hasattr(usage, "model_dump") else None,
        )


class AnthropicProvider:
    """Calls the Anthropic Messages API. Requires the ``anthropic`` package."""

    name = "anthropic"

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")

    def complete(self, prompt: Prompt, messages: List[Message]) -> RunResult:
        try:
            import anthropic  # type: ignore
        except ImportError as exc:  # pragma: no cover - depends on env
            raise ProviderError(
                "The 'anthropic' package is required. Install with: pip install anthropic"
            ) from exc

        client = anthropic.Anthropic(api_key=self.api_key, timeout=_request_timeout())

        # Anthropic takes system separately and only user/assistant turns.
        system = "\n\n".join(m.content for m in messages if m.role == "system")
        chat = [m.to_dict() for m in messages if m.role in ("user", "assistant")]

        params = _gen_params(prompt)
        params.setdefault("max_tokens", 1024)
        kwargs: dict = {
            "model": prompt.model_name,
            "messages": chat,
            **params,
        }
        if system:
            kwargs["system"] = system

        try:
            response = client.messages.create(**kwargs)
        except Exception as exc:  # pragma: no cover - network path
            raise ProviderError(f"Anthropic request failed: {exc}") from exc

        text = "".join(
            block.text for block in response.content if getattr(block, "type", "") == "text"
        )
        usage = getattr(response, "usage", None)
        return RunResult(
            text=text,
            model=prompt.model_name,
            provider="anthropic",
            messages=messages,
            dry_run=False,
            raw=response,
            usage=usage.model_dump() if usage and hasattr(usage, "model_dump") else None,
        )


# Registry of real providers by name.
_PROVIDERS = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
}


def provider_available(name: str) -> bool:
    """True if the named provider has its API key configured in the env."""
    env = API_KEY_ENV.get(name)
    return bool(env and os.environ.get(env))


def resolve_provider(name: str, *, force_offline: bool = False) -> Provider:
    """Return a provider for ``name``, degrading to :class:`EchoProvider`.

    Falls back to echo when: offline is forced, the provider is unknown, or no
    API key is configured.
    """
    if force_offline:
        return EchoProvider(reason="offline mode")
    if not name:
        return EchoProvider(reason="no model/provider set")
    factory = _PROVIDERS.get(name)
    if factory is None:
        return EchoProvider(reason=f"unknown provider {name!r}")
    if not provider_available(name):
        env = API_KEY_ENV.get(name, "API key")
        return EchoProvider(reason=f"{env} not set")
    return factory()


def known_providers() -> List[str]:
    return sorted(_PROVIDERS)
