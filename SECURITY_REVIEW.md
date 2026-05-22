# Security & Quality Review — promptbook

Date: 2026-05-22
Reviewer: autonomous application-security review
Scope: `src/promptbook/**`, CLI, packaging, CI, docs, dependencies (runtime + build).
Method: manual code audit + `bandit -r src` + `pip-audit` + targeted proof-of-concept exploits + `ruff check` + `pytest`.

---

## Trust model (established by this review)

promptbook loads `.prompt` files (YAML frontmatter + a Jinja2 template body) from a directory and
renders them with caller-supplied variables. The headline question is **how much a `.prompt`
author/variable supplier is trusted**.

Decision adopted in the fixes:

- **Template bodies and variable values are treated as untrusted.** Rendering now uses a Jinja2
  `SandboxedEnvironment`, so a malicious `.prompt` file (e.g. one pulled in from a third-party
  prompt pack, a PR, or an untrusted directory) cannot reach Python internals to execute code.
- **The prompt directory is a boundary.** Looking up a prompt by name must not escape that
  directory via `..` or absolute paths.
- **Snapshot file paths are derived from in-book prompt names** and are sanitized so a name can
  never write outside `__snapshots__/`.

This trust model is now documented in `SECURITY.md` and the README.

---

## Findings by severity

### CRITICAL

#### C1 — Server-Side Template Injection (SSTI) → arbitrary code execution
- **File:** `src/promptbook/render.py:31-38` (`_build_env`)
- **Detail:** Templates were rendered with a plain `jinja2.Environment`. Because `.prompt` bodies
  (and, via `_render_one`, the rendered output) are user-controlled, an attacker who controls a
  `.prompt` file can break out of the template sandbox and execute arbitrary Python/OS commands.
- **Proof of concept (confirmed before fix):**
  ```python
  from promptbook import Prompt
  p = Prompt.from_text(
      '---\n---\n{{ cycler.__init__.__globals__.os.popen("echo PWNED").read() }}'
  )
  print(p.render()[0].content)   # -> 'PWNED'
  ```
- **Impact:** Full RCE for anyone who can supply a `.prompt` file or control the prompt directory
  (CI fetching prompt packs, reviewing untrusted PRs, multi-tenant prompt stores, etc.).
  Confirmed by `bandit` B701 (`jinja2_autoescape_false`, CWE-94).
- **Fix:** Render with `jinja2.sandbox.SandboxedEnvironment`, which blocks access to dunder
  attributes and unsafe callables. Kept `StrictUndefined` (typo safety) and `autoescape=False`
  (output is LLM prompt text, not HTML — escaping HTML entities would corrupt prompts; the
  sandbox, not autoescape, is what mitigates the injection). A regression test now asserts the
  PoC raises `RenderError` instead of executing.

---

### HIGH

#### H1 — Path traversal in prompt lookup
- **File:** `src/promptbook/book.py:52-79` (`PromptBook.get`)
- **Detail:** `get(name)` builds `self.directory / (name + ".prompt")` and reads it directly with
  no containment check. A name containing `..` (or an absolute path) escapes the prompt directory.
- **Proof of concept (confirmed before fix):**
  ```python
  book = PromptBook("prompts")
  book.get("../secret")          # read ../secret.prompt outside the book
  book.get("/etc/passwd")        # absolute path read attempt
  ```
- **Impact:** Arbitrary `.prompt`-suffixed file disclosure outside the configured directory; in
  combination with C1, arbitrary files chosen by name become attacker-controlled templates.
- **Fix:** `get()` now resolves the candidate path and verifies it is contained within the
  resolved book directory before reading; traversal/absolute names raise `PromptNotFoundError`.
  The bare-stem lookup (already constrained to `rglob` results inside the directory) is unchanged.

---

### MEDIUM

#### M1 — Uncaught `ValueError` on out-of-tree names
- **File:** `src/promptbook/book.py:31-33` (`_name_for`) via `get`
- **Detail:** Before the H1 fix, an absolute path passed to `get()` reached `_name_for`, whose
  `path.relative_to(self.directory)` raised a bare `ValueError` (not a `PromptbookError`), so the
  CLI's `except PromptbookError` did not catch it and the command crashed with a traceback.
- **Impact:** Crash / poor UX; leaks a stack trace.
- **Fix:** Folded into H1 — out-of-tree names now raise `PromptNotFoundError` (a `PromptbookError`)
  which the CLI handles cleanly.

#### M2 — `bandit` B701: `autoescape=False`
- **File:** `src/promptbook/render.py:34`
- **Detail:** bandit flags `autoescape=False` as High. For promptbook the output is **plain prompt
  text sent to an LLM**, not HTML, so HTML autoescaping is the wrong control and would corrupt
  prompts (e.g. `&` → `&amp;`). The real mitigation for injection is the **sandbox** (C1).
- **Fix / disposition:** Sandbox added (C1). `autoescape=False` is kept intentionally and
  annotated with a `# nosec B701` comment plus a code comment explaining why HTML autoescape does
  not apply to prompt text. Documented here as intentionally retained.

#### M3 — No network timeouts on provider calls
- **File:** `src/promptbook/providers.py:101, 140` (OpenAI / Anthropic client construction)
- **Detail:** Clients were created without an explicit timeout, relying on SDK defaults (which can
  be long or, historically, unbounded), so a hung provider could block a CLI/library call
  indefinitely.
- **Impact:** Denial of availability / hangs in CI and scripts.
- **Fix:** Both clients are now constructed with an explicit, overridable timeout
  (`PROMPTBOOK_TIMEOUT`, default 60s). Errors still degrade to `ProviderError`.

---

### LOW / INFO

#### L1 — Supply chain: `setuptools` CVEs (build-time only)
- **Detail:** `pip-audit` reports vulnerabilities in `setuptools 65.5.0` present in the dev venv
  (PYSEC-2022-43012, PYSEC-2025-49, CVE-2024-6345 — path traversal / ReDoS / code-injection in
  `package_index`). `setuptools` is **not** a declared runtime or build dependency of promptbook
  (build backend is `hatchling`); it is only the interpreter's bundled installer.
- **Disposition:** Not shipped to users. Dev venv `setuptools`/`pip` upgraded during verification
  so the local audit is clean. The four declared runtime deps (`typer`, `rich`, `jinja2`,
  `pyyaml`) have **no** known vulnerabilities at the pinned floors. Runtime deps are version-floor
  pinned in `pyproject.toml`; `jinja2>=3.0` raised to `>=3.1.3` (the version that ships the modern
  sandbox and fixes prior Jinja CVEs).

#### L2 — No documented trust model / security policy
- **Fix:** Added `SECURITY.md` (trust model, reporting) and a "Security" section in the README.

#### L3 — `diff` reads arbitrary file paths
- **File:** `src/promptbook/cli.py:350-354`
- **Detail:** `promptbook diff A B` accepts a literal `.prompt` *path* as documented behavior
  (`"First prompt name or .prompt path"`), so it can read any path the user can read. This is an
  explicit, user-invoked local feature (the user already has shell access), not a traversal of an
  untrusted boundary, so it is left as-is by design. With the C1 sandbox, even a hostile file
  diffed here cannot execute code.

---

## Items checked and found OK (no change needed)

- **YAML loading** uses `yaml.safe_load` (`models.py:144`). No `yaml.load`/`Loader=` anywhere. OK.
- **Snapshot path safety** (`snapshots.py:48-50`): names are sanitized (`/` and `\` → `__`) and
  snapshots are derived from in-book prompt names, so writes stay inside `__snapshots__/`. No
  arbitrary file write. OK.
- **No `eval` / `exec` / `os.system` / `subprocess`** in the source. `_coerce_value` uses
  `json.loads`, not `eval`. OK.
- **API key handling:** keys are read from env (`OPENAI_API_KEY` / `ANTHROPIC_API_KEY`), passed to
  the SDK, and never logged or echoed. `RunResult.raw` holds the SDK response object but is not
  printed by the CLI. OK.
- **ReDoS:** the frontmatter and role-marker regexes are linear; pathological inputs parse in
  milliseconds. OK.
- **Encoding:** all file reads/writes specify `encoding="utf-8"`. OK.
- **Cross-platform paths:** uses `pathlib`; `get()` normalizes `\` → `/`. OK (Windows-tested).
- **Offline degradation:** `resolve_provider` falls back to `EchoProvider` correctly; never makes
  a network call without a key. OK.

---

## Verification (post-fix)

- `ruff check .` — clean.
- `pytest` — all tests green, including new regression tests for SSTI sandbox escape, path
  traversal, and timeout configuration.
- `bandit -r src` — the only remaining finding is the intentional, annotated B701 (see M2).
- `pip-audit` — no vulnerabilities in declared runtime dependencies; dev-venv build tooling
  upgraded.
- End-to-end CLI smoke: `list`, `render`, `run --offline`, `diff` exercised successfully.
