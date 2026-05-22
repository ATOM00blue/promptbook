"""Record and compare rendered-prompt snapshots for regression testing.

Snapshots are stored as JSON files under a ``__snapshots__`` directory next to
the prompts. Each snapshot captures the supplied variables and the rendered
messages so that a future render can be compared deterministically.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from .diffing import unified_diff
from .models import Message, Prompt

SNAPSHOT_DIR_NAME = "__snapshots__"
SNAPSHOT_VERSION = 1


@dataclass
class SnapshotResult:
    """Outcome of comparing a render against a stored snapshot."""

    name: str
    status: str  # "match" | "mismatch" | "missing"
    diff: str = ""

    @property
    def ok(self) -> bool:
        return self.status == "match"


def _messages_to_jsonable(messages: List[Message]) -> List[Dict[str, str]]:
    return [m.to_dict() for m in messages]


def _render_blob(messages: List[Message]) -> str:
    """Stable textual representation of messages used for diffing."""
    return "\n\n".join(f"<{m.role}>\n{m.content}" for m in messages)


def snapshot_dir(prompts_dir: Union[str, Path]) -> Path:
    return Path(prompts_dir) / SNAPSHOT_DIR_NAME


def snapshot_path(prompts_dir: Union[str, Path], name: str) -> Path:
    safe = name.replace("/", "__").replace("\\", "__")
    return snapshot_dir(prompts_dir) / f"{safe}.json"


def write_snapshot(
    prompts_dir: Union[str, Path],
    prompt: Prompt,
    variables: Dict[str, Any],
    messages: List[Message],
    *,
    output: Optional[str] = None,
) -> Path:
    """Persist a snapshot for ``prompt`` rendered with ``variables``."""
    path = snapshot_path(prompts_dir, prompt.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "version": SNAPSHOT_VERSION,
        "name": prompt.name,
        "model": prompt.model,
        "variables": variables,
        "messages": _messages_to_jsonable(messages),
    }
    if output is not None:
        payload["output"] = output
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return path


def load_snapshot(prompts_dir: Union[str, Path], name: str) -> Optional[Dict[str, Any]]:
    path = snapshot_path(prompts_dir, name)
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def compare_snapshot(
    prompts_dir: Union[str, Path],
    prompt: Prompt,
    messages: List[Message],
) -> SnapshotResult:
    """Compare freshly-rendered ``messages`` against the stored snapshot."""
    stored = load_snapshot(prompts_dir, prompt.name)
    if stored is None:
        return SnapshotResult(name=prompt.name, status="missing")

    stored_messages = [
        Message(role=m["role"], content=m["content"]) for m in stored.get("messages", [])
    ]
    expected = _render_blob(stored_messages)
    actual = _render_blob(messages)
    if expected == actual:
        return SnapshotResult(name=prompt.name, status="match")

    diff = unified_diff(expected, actual, a_label="snapshot", b_label="current")
    return SnapshotResult(name=prompt.name, status="mismatch", diff=diff)


def snapshot_variables(prompts_dir: Union[str, Path], name: str) -> Dict[str, Any]:
    """Return the variables recorded in a snapshot (empty if none)."""
    stored = load_snapshot(prompts_dir, name)
    if stored is None:
        return {}
    return dict(stored.get("variables", {}))
