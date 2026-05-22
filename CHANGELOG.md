# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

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
