"""promptbook — version, organize, and run your LLM prompts from plain files.

Public API:

    from promptbook import Prompt, PromptBook, Message, RunResult, render

    book = PromptBook("prompts")
    prompt = book.get("summarize")
    messages = prompt.render(text="hello", count=3)
    result = prompt.run(text="hello", count=3)
"""

from __future__ import annotations

from .book import PromptBook
from .errors import (
    MissingVariableError,
    PromptbookError,
    PromptNotFoundError,
    PromptParseError,
    ProviderError,
    RenderError,
    SnapshotMismatchError,
)
from .models import Message, Prompt, RunResult, Variable
from .providers import (
    AnthropicProvider,
    EchoProvider,
    OpenAIProvider,
    Provider,
    resolve_provider,
)
from .render import render_prompt

__version__ = "0.1.0"


def render(prompt: Prompt, **variables: object):
    """Convenience wrapper to render a :class:`Prompt` to messages."""
    return render_prompt(prompt, dict(variables))


__all__ = [
    "__version__",
    "Prompt",
    "PromptBook",
    "Message",
    "RunResult",
    "Variable",
    "Provider",
    "EchoProvider",
    "OpenAIProvider",
    "AnthropicProvider",
    "resolve_provider",
    "render",
    "render_prompt",
    "PromptbookError",
    "PromptNotFoundError",
    "PromptParseError",
    "RenderError",
    "MissingVariableError",
    "ProviderError",
    "SnapshotMismatchError",
]
