"""Jinja2 rendering and role splitting for prompts.

Role markers are written as Jinja2 comments (e.g. ``{# system #}``) so a
``.prompt`` file still reads cleanly as plain text. We split the *template body*
on these markers first, then render each segment, so the role structure is
preserved even though Jinja2 strips the comments during rendering.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any, Dict, List, Tuple

from jinja2 import StrictUndefined, TemplateError
from jinja2 import meta as jinja_meta
from jinja2.exceptions import SecurityError
from jinja2.sandbox import SandboxedEnvironment

from .errors import MissingVariableError, RenderError
from .models import ROLES, Message

if TYPE_CHECKING:  # pragma: no cover
    from .models import Prompt

# Matches a role marker written as a Jinja2 comment, e.g. ``{# system #}``,
# on its own line.
_ROLE_MARKER_RE = re.compile(
    r"^[ \t]*\{\#[ \t]*(" + "|".join(ROLES) + r")[ \t]*\#\}[ \t]*$",
    re.MULTILINE | re.IGNORECASE,
)


def _build_env() -> SandboxedEnvironment:
    # SandboxedEnvironment is required because ``.prompt`` bodies and variable
    # values are untrusted: it blocks access to dunder attributes / unsafe
    # callables, preventing template-injection (SSTI) -> code execution.
    #
    # ``autoescape`` stays False on purpose: the rendered output is plain prompt
    # text sent to an LLM, not HTML, so HTML-escaping would corrupt prompts
    # (e.g. ``&`` -> ``&amp;``). The sandbox -- not autoescaping -- is what
    # mitigates injection here.  # nosec B701
    return SandboxedEnvironment(
        undefined=StrictUndefined,
        autoescape=False,  # nosec B701 - prompt text, not HTML; sandbox mitigates injection
        trim_blocks=False,
        lstrip_blocks=False,
        keep_trailing_newline=False,
    )


def split_segments(body: str) -> List[Tuple[str, str]]:
    """Split a template body into ``(role, segment_text)`` pairs.

    Text before the first marker becomes a ``system`` segment when non-empty.
    With no markers, the whole body is one ``user`` segment.
    """
    matches = list(_ROLE_MARKER_RE.finditer(body))
    if not matches:
        return [("user", body)]

    segments: List[Tuple[str, str]] = []
    preamble = body[: matches[0].start()]
    if preamble.strip():
        segments.append(("system", preamble))

    for i, match in enumerate(matches):
        role = match.group(1).lower()
        start = match.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(body)
        segments.append((role, body[start:end]))
    return segments


def split_roles(text: str) -> List[Message]:
    """Split already-rendered text into messages on role markers.

    Retained for direct use on plain text; rendering uses
    :func:`split_segments` instead so markers survive Jinja2.
    """
    segments = split_segments(text)
    messages: List[Message] = []
    for role, content in segments:
        stripped = content.strip()
        if stripped:
            messages.append(Message(role=role, content=stripped))
    return messages


def find_variables(body: str) -> List[str]:
    """Return the set of undeclared Jinja2 variables referenced in ``body``."""
    env = _build_env()
    try:
        ast = env.parse(body)
    except TemplateError as exc:  # pragma: no cover - error path
        raise RenderError(f"Template syntax error: {exc}") from exc
    return sorted(jinja_meta.find_undeclared_variables(ast))


def _render_one(
    env: SandboxedEnvironment, source: str, prompt_name: str, variables: Dict[str, Any]
) -> str:
    try:
        template = env.from_string(source)
        return template.render(**variables)
    except SecurityError as exc:
        # Sandbox blocked an attempt to reach unsafe attributes/callables
        # (template injection). Surface as a render error, never execute.
        raise RenderError(
            f"Blocked unsafe template operation while rendering {prompt_name!r}: {exc}"
        ) from exc
    except TemplateError as exc:
        message = str(exc)
        if "is undefined" in message:
            raise MissingVariableError(
                f"Missing variable while rendering {prompt_name!r}: {message}"
            ) from exc
        raise RenderError(f"Failed to render {prompt_name!r}: {message}") from exc


def render_prompt(prompt: Prompt, variables: Dict[str, Any]) -> List[Message]:
    """Render a :class:`Prompt` to a list of messages with strict variables."""
    merged = prompt.merged_variables(variables)

    # Enforce explicitly-declared required variables up front for a clear error.
    missing_required = [
        name for name, var in prompt.variables.items() if var.required and name not in merged
    ]
    if missing_required:
        raise MissingVariableError(
            "Missing required variable(s): " + ", ".join(sorted(missing_required))
        )

    env = _build_env()
    messages: List[Message] = []
    for role, segment in split_segments(prompt.body):
        rendered = _render_one(env, segment, prompt.name, merged).strip()
        if rendered:
            messages.append(Message(role=role, content=rendered))
    return messages
