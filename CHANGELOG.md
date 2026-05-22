# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Security
- **Template injection (SSTI) hardening.** Prompt rendering now uses a Jinja2
  `SandboxedEnvironment`, so a malicious `.prompt` file or variable value can no longer reach
  Python internals to execute code; blocked operations raise `RenderError`. `.prompt` bodies and
  variables are now treated as untrusted (see `SECURITY.md`).
- **Path-traversal fix.** `PromptBook.get()` (and the `show`/`render`/`run`/`snapshot` CLI
  commands) no longer resolve names containing `..` or absolute paths outside the prompt
  directory; such names raise `PromptNotFoundError` instead of reading arbitrary files.
- **Network timeouts.** Live OpenAI/Anthropic calls now use a request timeout (default 60s,
  override with `PROMPTBOOK_TIMEOUT`) so a stuck provider cannot hang the process.

### Changed
- Raised the minimum `jinja2` to `>=3.1.3` for the hardened sandbox and prior CVE fixes.

### Added
- `SECURITY.md` documenting the trust model and reporting process, plus a README "Security"
  section.
- Regression tests for SSTI sandboxing, path traversal, and timeout configuration.

## [0.1.0] - 2026-05-22

Initial release.

### Added
- `.prompt` file format: YAML frontmatter (model, params, declared variables) + Jinja2 body.
- Role markers (`{# system #}`, `{# user #}`, `{# assistant #}`) that split a rendered body
  into chat messages.
- Strict variable rendering (`StrictUndefined`) with required/default declarations.
- CLI (`promptbook` / `pb`): `list`, `show`, `render`, `run`, `diff`, `snapshot`, `test`,
  `providers`.
- Provider abstraction with OpenAI and Anthropic support and a deterministic offline
  `EchoProvider` fallback so the tool works with no API key.
- Snapshot-based regression testing with `snapshot` / `test --update`.
- Importable library API: `Prompt`, `PromptBook`, `Message`, `RunResult`, `render`.
- Example prompts and a full pytest suite (provider calls mocked).
- CI on Linux and Windows for Python 3.9–3.12.

[Unreleased]: https://github.com/ATOM00blue/promptbook/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/ATOM00blue/promptbook/releases/tag/v0.1.0
