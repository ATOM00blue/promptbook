"""Typed exceptions for promptbook."""

from __future__ import annotations


class PromptbookError(Exception):
    """Base class for all promptbook errors."""


class PromptNotFoundError(PromptbookError):
    """Raised when a named prompt cannot be found in a prompt book."""


class PromptParseError(PromptbookError):
    """Raised when a ``.prompt`` file cannot be parsed."""


class RenderError(PromptbookError):
    """Raised when a template fails to render (e.g. a missing variable)."""


class MissingVariableError(RenderError):
    """Raised when a required variable is not supplied at render time."""


class ProviderError(PromptbookError):
    """Raised when a provider call fails."""


class SnapshotMismatchError(PromptbookError):
    """Raised when rendered output differs from a recorded snapshot."""
