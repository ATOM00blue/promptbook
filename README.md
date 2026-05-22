# promptbook

> Version, organize, and run your LLM prompts from plain files — **prompts as code.**

[![CI](https://github.com/ATOM00blue/promptbook/actions/workflows/ci.yml/badge.svg)](https://github.com/ATOM00blue/promptbook/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/promptbook.svg)](https://pypi.org/project/promptbook/)
[![Python](https://img.shields.io/badge/python-3.9%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

`promptbook` keeps your LLM prompts where they belong: **in your repo, as plain files** you can
diff, review, and run. No account. No server. Works fully offline.

A prompt is a `.prompt` file — YAML frontmatter (model + params) plus a Jinja2 template body.
The CLI lists, renders, runs, diffs, and snapshots them. The library lets you load and run them
from your own code.

```text
prompts/summarize.prompt
┌────────────────────────────────────────────┐
│ ---                                          │
│ model: openai/gpt-4o-mini                    │
│ description: Summarize text into N bullets.  │
│ temperature: 0.3                             │
│ input:                                       │
│   variables:                                 │
│     text: {required: true}                   │
│     count: {default: 3}                      │
│ ---                                          │
│ {# system #}                                 │
│ You are a precise summarizer.                │
│                                              │
│ {# user #}                                   │
│ Summarize into {{ count }} bullets:          │
│ {{ text }}                                   │
└────────────────────────────────────────────┘
```

---

## Why promptbook?

| | promptbook | PromptLayer / Langfuse | promptfoo |
| --- | --- | --- | --- |
| Prompts live in **your git repo** | ✅ | ⚠️ (DB / cloud) | ✅ |
| Works **offline / no account** | ✅ | ❌ | ✅ |
| **One file** = config + template | ✅ | ⚠️ | ⚠️ |
| **Render & run** from CLI | ✅ | ⚠️ | ⚠️ |
| **Diff** prompt versions | ✅ | ✅ | ⚠️ |
| **Snapshot** regression tests | ✅ | ⚠️ | ✅ |
| Importable Python **library** | ✅ | ✅ | ⚠️ |
| Footprint | tiny | platform | framework |

`promptbook` is intentionally small and focused: treat prompts like source code.

## Install

```bash
pip install promptbook            # core (offline echo provider works out of the box)
pip install "promptbook[all]"     # + openai and anthropic SDKs

# or with pipx / uv
pipx install promptbook
uv tool install promptbook
```

Two console commands are installed: `promptbook` and the short alias `pb`.

## Quickstart

```bash
# Grab the example prompts (or write your own under ./prompts)
promptbook list -d examples/prompts

# Inspect a prompt
pb show summarize -d examples/prompts

# Render the template with variables (no API call)
pb render summarize -d examples/prompts -v text="Long article..." -v count=5

# Run it. With no API key set, it does a deterministic offline "dry run".
pb run summarize -d examples/prompts -v text="Long article..." -v count=5

# Set a key to run for real
export OPENAI_API_KEY=sk-...     # Windows: $env:OPENAI_API_KEY="sk-..."
pb run summarize -d examples/prompts -v text="Long article..."
```

By default promptbook looks in `./prompts`. Override with `-d/--prompts-dir` or the
`PROMPTBOOK_DIR` environment variable.

## The `.prompt` file format

A `.prompt` file is YAML frontmatter (between `---`) followed by a Jinja2 template body.

```
---
model: openai/gpt-4o-mini        # provider/model
description: Short human summary
temperature: 0.3                 # any generation params pass through
max_tokens: 512
tags: [summarization]
input:
  variables:
    text:  {required: true, description: "Source text"}
    count: {default: 3}
---
{# system #}
You are a precise summarizer.

{# user #}
Summarize into {{ count }} bullet points:

{{ text }}
```

**Frontmatter**

- `model` — `provider/model`, e.g. `openai/gpt-4o-mini` or `anthropic/claude-3-5-haiku-latest`.
- `description`, `tags` — metadata.
- Any other key (`temperature`, `max_tokens`, `top_p`, `stop`, ...) is forwarded to the provider.
- `input.variables` — declare variables with `required` and/or `default`. Shorthand
  `count: 3` means "default 3".

**Body (Jinja2)**

- Use `{{ variable }}`, `{% if %}`, filters like `{{ items | join(", ") }}`, etc.
- **Role markers** `{# system #}`, `{# user #}`, `{# assistant #}` (each on its own line)
  split the body into chat messages. They're Jinja2 comments, so the file still renders as
  clean plain text. No markers → the whole body is a single `user` message.
- Rendering is **strict**: referencing an undefined variable is an error, so typos surface
  immediately instead of silently producing empty strings.

## CLI reference

| Command | What it does |
| --- | --- |
| `promptbook list` | Table of prompts (name, model, vars, description). `--json` for machine output. |
| `promptbook show NAME` | Metadata, declared variables, and body. `--raw` prints the file. |
| `promptbook render NAME -v k=v` | Render the template to chat messages. `--json` for raw messages. |
| `promptbook run NAME -v k=v` | Render then call the provider. `--offline` forces the echo provider. |
| `promptbook diff A B` | Unified diff of two prompts (file source, or `--rendered` output). Exits 1 if different. |
| `promptbook snapshot NAME -v k=v` | Record rendered output to `__snapshots__/`. `--run` also records provider output. |
| `promptbook test` | Re-render and compare against snapshots. `--update` rewrites them. |
| `promptbook providers` | Show providers and whether their API key is configured. |

Values passed via `-v/--var` are auto-coerced: `count=3` → int, `formal=true` → bool,
`tags=["a","b"]` → JSON list; everything else stays a string.

### Offline by default, real when you want it

`run` **never crashes for lack of an API key.** If the relevant key
(`OPENAI_API_KEY` / `ANTHROPIC_API_KEY`) is missing — or the SDK isn't installed — promptbook
falls back to a deterministic **echo provider** and marks the result `dry_run`. Set a key and it
calls the real provider. This makes prompts safe to render in CI and easy to test locally.

Live provider calls use a request timeout (default 60 seconds) so a stuck provider can't hang your
process. Override it with the `PROMPTBOOK_TIMEOUT` environment variable (in seconds).

### Regression snapshots

```bash
pb snapshot summarize -d examples/prompts -v text="hello" -v count=2
# ...edit the prompt...
pb test -d examples/prompts        # fails (exit 1) if the rendered output changed
pb test -d examples/prompts -u     # accept the new output
```

Snapshots are JSON files under `prompts/__snapshots__/` — commit them so prompt changes show
up in code review.

## Library API

```python
from promptbook import PromptBook, Prompt

book = PromptBook("examples/prompts")
print(book.names())                       # ['summarize', 'support/triage', 'translate']

prompt = book.get("summarize")
messages = prompt.render(text="Long article...", count=5)
for m in messages:
    print(m.role, "->", m.content[:40])

# Run against the configured provider (echo if no key is set)
result = prompt.run(text="Long article...", count=5)
print(result.provider, result.model, result.dry_run)
print(result.text)

# Load a single file directly
p = Prompt.from_file("examples/prompts/translate.prompt")
print(p.render(text="Hello", language="French")[0].content)
```

Inject your own provider (anything with a `complete(prompt, messages) -> RunResult`):

```python
from promptbook import EchoProvider
result = prompt.run(text="...", provider=EchoProvider())
```

Public objects: `Prompt`, `PromptBook`, `Message`, `RunResult`, `Variable`, `Provider`,
`OpenAIProvider`, `AnthropicProvider`, `EchoProvider`, `render`.

## FAQ

**Does it call the network without my key?** No. With no key it uses the offline echo provider.

**Which providers are supported?** OpenAI and Anthropic out of the box. The provider layer is a
simple protocol — bring your own by passing a `provider=` to `run()`.

**Why Jinja2 instead of Handlebars (Dotprompt)?** Jinja2 is the standard Python templating
engine — familiar, powerful, and dependency-light for Python users. The frontmatter idea is
inspired by [Dotprompt](https://github.com/google/dotprompt).

**Where are my prompts looked up?** `./prompts` by default; override with `-d` or
`PROMPTBOOK_DIR`. Nested folders become names like `support/triage`.

**Is it cross-platform?** Yes — tested on Linux and Windows, Python 3.9–3.12.

## Security

`.prompt` template bodies and variable values are treated as **untrusted**. Templates render in a
Jinja2 [`SandboxedEnvironment`](https://jinja.palletsprojects.com/en/latest/sandbox/), so a hostile
`.prompt` file cannot use template injection to reach Python internals or execute code — an unsafe
operation raises a `RenderError`. Prompt lookups are confined to the prompt directory (no `..`
traversal or absolute-path escapes), YAML is parsed with `safe_load`, and live provider calls use a
timeout (`PROMPTBOOK_TIMEOUT`, default 60s). See [SECURITY.md](SECURITY.md) for the full trust model
and how to report issues.

## Contributing

Contributions welcome! See [CONTRIBUTING.md](CONTRIBUTING.md). In short:

```bash
git clone https://github.com/ATOM00blue/promptbook
cd promptbook
python -m venv .venv && . .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
pytest
```

## License

[MIT](LICENSE) © 2026 ATOM00blue
