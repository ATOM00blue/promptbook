# Security Policy

## Trust model

`promptbook` renders `.prompt` files (YAML frontmatter + a Jinja2 template body) with
caller-supplied variables.

- **Template bodies and variable values are treated as untrusted.** Rendering uses a Jinja2
  [`SandboxedEnvironment`](https://jinja.palletsprojects.com/en/latest/sandbox/), which blocks
  access to Python internals (dunder attributes, unsafe callables). A malicious `.prompt` file
  cannot use template injection to execute code. Attempting an unsafe operation raises a
  `RenderError` instead of running.
- **The prompt directory is a boundary.** Looking up a prompt by name cannot escape the configured
  directory via `..` traversal or an absolute path; such names raise `PromptNotFoundError`.
- **YAML is parsed with `yaml.safe_load`** — no arbitrary Python object construction.
- **Snapshot files are written only inside `__snapshots__/`**, with prompt names sanitized so a
  name can never be used to write outside that directory.
- **API keys** are read from environment variables (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`),
  forwarded to the provider SDK, and never logged.
- **Live provider calls have a timeout** (default 60s, override with `PROMPTBOOK_TIMEOUT`) so a
  stuck provider cannot hang your process indefinitely.

### Out of scope

- The `promptbook diff A B` command accepts a literal file *path* for either operand by design, so
  it can read any file the invoking user can already read. This is an explicit, local,
  user-invoked convenience and is not a privilege boundary.

## Reporting a vulnerability

Please open a private security advisory on GitHub
(<https://github.com/ATOM00blue/promptbook/security/advisories/new>) or open an issue describing
the impact and reproduction steps. We aim to respond promptly.
