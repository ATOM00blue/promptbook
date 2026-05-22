# Contributing to promptbook

Thanks for your interest in improving promptbook! This project aims to stay small, focused,
and friendly.

## Getting set up

```bash
git clone https://github.com/ATOM00blue/promptbook
cd promptbook
python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
```

## Development workflow

- **Run the tests:** `pytest`
- **With coverage:** `pytest --cov=promptbook`
- **Lint & format:** `ruff check .` and `ruff format .`
- **Try the CLI locally:** `promptbook list -d examples/prompts`

All provider calls in tests are mocked — the suite runs fully offline. Please keep it that way:
never make real network calls in tests.

## Guidelines

- Keep the core dependency-light. The OpenAI/Anthropic SDKs are **optional** extras and must be
  imported lazily so the base install stays small and offline-friendly.
- New behavior needs tests. Aim to keep coverage high.
- Match the existing style: type hints, docstrings, `from __future__ import annotations`.
- Stay in scope: promptbook is about managing/rendering/running prompt files. Big features like
  full eval harnesses or hosted dashboards are out of scope by design.

## Submitting changes

1. Fork and create a feature branch.
2. Make your change with tests and docs.
3. Ensure `pytest` and `ruff check .` pass.
4. Open a pull request describing the motivation and approach.

## Reporting bugs

Open an issue with a minimal reproduction: the `.prompt` file (or a snippet), the command you
ran, what you expected, and what happened. Include your OS and Python version.

By contributing you agree that your contributions are licensed under the MIT License.
