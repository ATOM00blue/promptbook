# promptbook — Plan & Spec

> Version, organize, and run your LLM prompts from plain files — prompts as code.

## 1. Problem & positioning

Most prompt-management tooling falls into two camps:

- **Heavy SaaS platforms** (PromptLayer, Langfuse, Humanloop) — great observability, but
  require an account, a server, and network egress. Your prompts live in someone else's database.
- **Eval-first frameworks** (promptfoo) — powerful for testing, but heavyweight when all you
  want is to keep a few prompts tidy, render them, and run them.

**Gap:** a tiny, local-first, git-friendly tool that treats prompts the way we treat code —
plain files in your repo, diffable, reviewable, importable as a library, runnable from a CLI.
No account, no server, works offline.

**promptbook** fills that gap. Inspired by Google's Dotprompt format, but Pythonic
(Jinja2 templating) and provider-agnostic.

## 2. The `.prompt` file format

A `.prompt` file is YAML frontmatter + a Jinja2-templated body:

```
---
model: openai/gpt-4o-mini
description: Summarize text into N bullet points
temperature: 0.3
max_tokens: 512
input:
  variables:
    text: {required: true}
    count: {default: 3}
---
{# system #}
You are a precise summarizer.

{# user #}
Summarize the following into {{ count }} bullet points:

{{ text }}
```

- **Frontmatter** (between `---`): `model` (as `provider/model`), `description`, generation
  params (`temperature`, `max_tokens`, `top_p`, ...), and an optional `input.variables` map
  declaring variables with `required`/`default`.
- **Body**: Jinja2 template. Role markers `{# system #}`, `{# user #}`, `{# assistant #}`
  split the body into chat messages. If no markers are present, the whole body is a single
  user message. Markers are Jinja2 comments, so the file still renders cleanly as plain text.
- **Strict variables**: rendering with `StrictUndefined` so typos surface immediately.

## 3. CLI surface (`promptbook` / alias `pb`)

| Command | Purpose |
| --- | --- |
| `promptbook list` | List prompts in the prompt dir (table: name, model, description). |
| `promptbook show NAME` | Show metadata + declared variables for a prompt. |
| `promptbook render NAME --var k=v` | Render the template to messages; `--json` for raw. |
| `promptbook run NAME --var k=v` | Render then call the provider. Degrades to a dry-run when no API key. |
| `promptbook diff A B` | Diff two prompt files (or two git revisions of one). |
| `promptbook snapshot NAME --var ...` | Record rendered output (and optionally run output) to `__snapshots__/`. |
| `promptbook test` | Re-render/compare against recorded snapshots (regression check). |
| `promptbook providers` | Show detected providers and whether their API key is set. |

Global options: `--prompts-dir/-d` (default `./prompts`, env `PROMPTBOOK_DIR`), `--version`.

## 4. Library API

```python
from promptbook import Prompt, PromptBook, render

book = PromptBook("prompts")          # discover .prompt files
p = book.get("summarize")             # -> Prompt
messages = p.render(text="...", count=5)   # -> list[Message]
result = p.run(text="...", count=5)        # -> RunResult (calls provider)

# or load a single file
p = Prompt.from_file("prompts/summarize.prompt")
```

Objects: `Prompt`, `Message`, `RunResult`, `PromptBook`. Provider abstraction via a
`Provider` protocol with `OpenAIProvider`, `AnthropicProvider`, and an `EchoProvider`
(offline, deterministic — used when no key is set and for tests).

## 5. Providers & graceful degradation

- Provider chosen from the `provider/model` string. SDKs imported lazily.
- If the SDK isn't installed or the API key env var is missing, `run` falls back to the
  **EchoProvider**: returns a deterministic stub response and clearly marks `dry_run=True`.
  This keeps the tool usable and testable offline; nothing ever crashes for lack of a key.
- Keys read from env: `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`.

## 6. Package layout

```
promptbook/
  pyproject.toml          # PEP 621, hatchling, console entry points
  README.md  LICENSE  CONTRIBUTING.md  CHANGELOG.md  PLAN.md  .gitignore
  .github/workflows/ci.yml
  src/promptbook/
    __init__.py           # public API re-exports + __version__
    models.py             # Prompt, Message, RunResult, frontmatter parsing
    book.py               # PromptBook discovery
    render.py             # Jinja2 render + role splitting + strict vars
    providers.py          # Provider protocol, Echo/OpenAI/Anthropic
    snapshots.py          # snapshot record/compare
    diffing.py            # unified diff helpers
    cli.py                # Typer app
    errors.py             # typed exceptions
  examples/prompts/       # sample .prompt files
  tests/                  # pytest suite (mock provider calls)
```

## 7. Quality bar

- Cross-platform (Windows-first verified), Python 3.9+.
- Typer + Rich CLI, Jinja2 + PyYAML core, zero required provider deps.
- Real pytest suite with mocked provider calls; CI on Linux + Windows, py3.9–3.12.
- Clean typed code, docstrings, MIT license.
