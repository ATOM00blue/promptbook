"""Core data models and ``.prompt`` file parsing.

A ``.prompt`` file is YAML frontmatter delimited by ``---`` followed by a
Jinja2-templated body. Role markers (``{# system #}``, ``{# user #}``,
``{# assistant #}``) split the rendered body into chat messages.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import yaml

from .errors import PromptParseError

# Recognised chat roles.
ROLES = ("system", "user", "assistant")

_FRONTMATTER_RE = re.compile(
    r"^\s*---[ \t]*\r?\n(?P<frontmatter>.*?)(?:\r?\n)?---[ \t]*\r?\n?(?P<body>.*)$",
    re.DOTALL,
)


@dataclass
class Message:
    """A single chat message with a role and content."""

    role: str
    content: str

    def to_dict(self) -> Dict[str, str]:
        return {"role": self.role, "content": self.content}

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"[{self.role}] {self.content}"


@dataclass
class Variable:
    """Declaration of a template variable from frontmatter ``input.variables``."""

    name: str
    required: bool = False
    default: Any = None
    description: str = ""

    @classmethod
    def from_spec(cls, name: str, spec: Any) -> Variable:
        if spec is None:
            return cls(name=name)
        if not isinstance(spec, dict):
            # Shorthand: ``count: 3`` means a default value.
            return cls(name=name, default=spec)
        return cls(
            name=name,
            required=bool(spec.get("required", False)),
            default=spec.get("default"),
            description=str(spec.get("description", "")),
        )


@dataclass
class RunResult:
    """Result of running a prompt against a provider."""

    text: str
    model: str
    provider: str
    messages: List[Message]
    dry_run: bool = False
    raw: Any = None
    usage: Optional[Dict[str, Any]] = None

    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.text


@dataclass
class Prompt:
    """An in-memory representation of a ``.prompt`` file."""

    name: str
    body: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    variables: Dict[str, Variable] = field(default_factory=dict)
    path: Optional[Path] = None

    # -- convenience accessors -------------------------------------------------
    @property
    def model(self) -> str:
        """The fully-qualified ``provider/model`` string (may be empty)."""
        return str(self.metadata.get("model", "") or "")

    @property
    def provider(self) -> str:
        """Provider portion of ``model`` (text before the first ``/``)."""
        model = self.model
        if "/" in model:
            return model.split("/", 1)[0]
        return ""

    @property
    def model_name(self) -> str:
        """Model portion of ``model`` (text after the first ``/``)."""
        model = self.model
        if "/" in model:
            return model.split("/", 1)[1]
        return model

    @property
    def description(self) -> str:
        return str(self.metadata.get("description", "") or "")

    @property
    def params(self) -> Dict[str, Any]:
        """Generation parameters (everything except reserved keys)."""
        reserved = {"model", "description", "input", "name", "tags"}
        return {k: v for k, v in self.metadata.items() if k not in reserved}

    @property
    def tags(self) -> List[str]:
        tags = self.metadata.get("tags", []) or []
        if isinstance(tags, str):
            return [tags]
        return list(tags)

    # -- construction ----------------------------------------------------------
    @classmethod
    def from_text(cls, text: str, name: str = "prompt", path: Optional[Path] = None) -> Prompt:
        """Parse raw ``.prompt`` file contents into a :class:`Prompt`."""
        metadata: Dict[str, Any] = {}
        body = text

        match = _FRONTMATTER_RE.match(text)
        if match:
            raw_fm = match.group("frontmatter")
            body = match.group("body")
            if raw_fm.strip():
                try:
                    loaded = yaml.safe_load(raw_fm)
                except yaml.YAMLError as exc:  # pragma: no cover - error path
                    raise PromptParseError(f"Invalid YAML frontmatter in {name!r}: {exc}") from exc
                if loaded is None:
                    loaded = {}
                if not isinstance(loaded, dict):
                    raise PromptParseError(
                        f"Frontmatter in {name!r} must be a mapping, got {type(loaded).__name__}"
                    )
                metadata = loaded

        variables = cls._parse_variables(metadata)
        return cls(
            name=name,
            body=body,
            metadata=metadata,
            variables=variables,
            path=path,
        )

    @classmethod
    def from_file(cls, path: Union[str, Path]) -> Prompt:
        """Load a :class:`Prompt` from a ``.prompt`` file on disk."""
        path = Path(path)
        if not path.exists():
            raise PromptParseError(f"Prompt file not found: {path}")
        text = path.read_text(encoding="utf-8")
        name = path.stem
        return cls.from_text(text, name=name, path=path)

    @staticmethod
    def _parse_variables(metadata: Dict[str, Any]) -> Dict[str, Variable]:
        variables: Dict[str, Variable] = {}
        input_spec = metadata.get("input") or {}
        if isinstance(input_spec, dict):
            var_specs = input_spec.get("variables") or {}
            if isinstance(var_specs, dict):
                for name, spec in var_specs.items():
                    variables[str(name)] = Variable.from_spec(str(name), spec)
        return variables

    # -- rendering / running ---------------------------------------------------
    def render(self, **variables: Any) -> List[Message]:
        """Render this prompt's body into a list of chat messages.

        Imported lazily to avoid a hard dependency cycle.
        """
        from .render import render_prompt

        return render_prompt(self, variables)

    def render_text(self, **variables: Any) -> str:
        """Render to a single string (messages joined with role headers)."""
        messages = self.render(**variables)
        if len(messages) == 1 and messages[0].role == "user":
            return messages[0].content
        return "\n\n".join(f"<{m.role}>\n{m.content}" for m in messages)

    def run(self, *, provider: Any = None, **variables: Any) -> RunResult:
        """Render and run this prompt against a provider."""
        from .providers import resolve_provider

        messages = self.render(**variables)
        prov = provider if provider is not None else resolve_provider(self.provider)
        return prov.complete(self, messages)

    def merged_variables(self, supplied: Dict[str, Any]) -> Dict[str, Any]:
        """Combine declared defaults with supplied values."""
        merged: Dict[str, Any] = {}
        for name, var in self.variables.items():
            if var.default is not None:
                merged[name] = var.default
        merged.update(supplied)
        return merged
