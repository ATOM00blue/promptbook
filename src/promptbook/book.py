"""Discovery of ``.prompt`` files in a directory tree."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Iterator, List, Union

from .errors import PromptNotFoundError
from .models import Prompt

PROMPT_SUFFIX = ".prompt"


class PromptBook:
    """A collection of prompts discovered under a directory.

    Prompts are addressed by name. The name is the file's path relative to the
    book root, without the ``.prompt`` suffix, using ``/`` separators
    (e.g. ``support/triage``). The bare stem also resolves when unambiguous.
    """

    def __init__(self, directory: Union[str, Path] = "prompts"):
        self.directory = Path(directory)

    # -- discovery -------------------------------------------------------------
    def _iter_files(self) -> Iterator[Path]:
        if not self.directory.exists():
            return iter(())
        return iter(sorted(self.directory.rglob(f"*{PROMPT_SUFFIX}")))

    def _name_for(self, path: Path) -> str:
        rel = path.relative_to(self.directory).with_suffix("")
        return rel.as_posix()

    def _is_within(self, candidate: Path) -> bool:
        """True if ``candidate`` resolves to a location inside the book root.

        Guards against path traversal (``..``) and absolute paths supplied as a
        prompt name, which would otherwise read files outside the book.
        """
        try:
            base = self.directory.resolve()
            resolved = candidate.resolve()
        except OSError:  # pragma: no cover - resolution failure
            return False
        try:
            resolved.relative_to(base)
            return True
        except ValueError:
            return False

    def names(self) -> List[str]:
        """All prompt names in the book, sorted."""
        return [self._name_for(p) for p in self._iter_files()]

    def all(self) -> List[Prompt]:
        """Load and return every prompt in the book."""
        prompts: List[Prompt] = []
        for path in self._iter_files():
            prompt = Prompt.from_file(path)
            prompt.name = self._name_for(path)
            prompts.append(prompt)
        return prompts

    def as_dict(self) -> Dict[str, Prompt]:
        return {p.name: p for p in self.all()}

    # -- lookup ----------------------------------------------------------------
    def get(self, name: str) -> Prompt:
        """Load a single prompt by name (with or without ``.prompt`` suffix)."""
        name = name.replace("\\", "/")
        if name.endswith(PROMPT_SUFFIX):
            name = name[: -len(PROMPT_SUFFIX)]

        # 1. Exact relative-path match. Reject names that escape the book root
        #    (``..`` traversal or absolute paths) before touching the filesystem.
        direct = self.directory / (name + PROMPT_SUFFIX)
        if self._is_within(direct) and direct.is_file():
            prompt = Prompt.from_file(direct)
            prompt.name = self._name_for(direct)
            return prompt

        # 2. Bare stem match (unambiguous). Only the final path component is used
        #    as the stem, so traversal segments cannot reach outside the book.
        stem = name.split("/")[-1]
        matches = [p for p in self._iter_files() if p.stem == stem]
        if len(matches) == 1:
            prompt = Prompt.from_file(matches[0])
            prompt.name = self._name_for(matches[0])
            return prompt
        if len(matches) > 1:
            options = ", ".join(self._name_for(m) for m in matches)
            raise PromptNotFoundError(f"Ambiguous prompt {name!r}; matches: {options}")

        available = ", ".join(self.names()) or "(none)"
        raise PromptNotFoundError(
            f"Prompt {name!r} not found in {self.directory}. Available: {available}"
        )

    def __contains__(self, name: str) -> bool:
        try:
            self.get(name)
            return True
        except PromptNotFoundError:
            return False

    def __iter__(self) -> Iterator[Prompt]:
        return iter(self.all())

    def __len__(self) -> int:
        return sum(1 for _ in self._iter_files())
