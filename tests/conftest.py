"""Shared pytest fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

SUMMARIZE = """\
---
model: openai/gpt-4o-mini
description: Summarize text.
temperature: 0.3
input:
  variables:
    text:
      required: true
    count:
      default: 3
---
{# system #}
You are a summarizer.

{# user #}
Summarize into {{ count }} bullets:

{{ text }}
"""

PLAIN = """\
---
model: anthropic/claude-3-5-haiku-latest
description: A plain single-message prompt.
---
Say hello to {{ name }}.
"""

NESTED = """\
---
model: openai/gpt-4o-mini
description: Nested prompt.
---
{# user #}
Hi {{ who }}
"""


@pytest.fixture
def prompts_dir(tmp_path: Path) -> Path:
    d = tmp_path / "prompts"
    d.mkdir()
    (d / "summarize.prompt").write_text(SUMMARIZE, encoding="utf-8")
    (d / "plain.prompt").write_text(PLAIN, encoding="utf-8")
    nested = d / "support"
    nested.mkdir()
    (nested / "nested.prompt").write_text(NESTED, encoding="utf-8")
    return d
