"""End-to-end CLI tests using Typer's CliRunner."""

from __future__ import annotations

from typer.testing import CliRunner

from promptbook import __version__
from promptbook.cli import app

runner = CliRunner()


def test_version():
    result = runner.invoke(app, ["--version"])
    assert result.exit_code == 0
    assert __version__ in result.stdout


def test_list(prompts_dir):
    result = runner.invoke(app, ["list", "-d", str(prompts_dir)])
    assert result.exit_code == 0
    assert "summarize" in result.stdout
    assert "support/nested" in result.stdout


def test_list_json(prompts_dir):
    result = runner.invoke(app, ["list", "-d", str(prompts_dir), "--json"])
    assert result.exit_code == 0
    assert "summarize" in result.stdout
    assert "openai/gpt-4o-mini" in result.stdout


def test_list_empty(tmp_path):
    result = runner.invoke(app, ["list", "-d", str(tmp_path / "none")])
    assert result.exit_code == 0


def test_show(prompts_dir):
    result = runner.invoke(app, ["show", "summarize", "-d", str(prompts_dir)])
    assert result.exit_code == 0
    assert "summarize" in result.stdout
    assert "text" in result.stdout


def test_show_missing(prompts_dir):
    result = runner.invoke(app, ["show", "nope", "-d", str(prompts_dir)])
    assert result.exit_code == 1


def test_render(prompts_dir):
    result = runner.invoke(
        app,
        ["render", "summarize", "-d", str(prompts_dir), "-v", "text=hello", "-v", "count=2"],
    )
    assert result.exit_code == 0
    assert "summarizer" in result.stdout
    assert "2 bullets" in result.stdout


def test_render_json(prompts_dir):
    result = runner.invoke(
        app,
        ["render", "summarize", "-d", str(prompts_dir), "-v", "text=hi", "--json"],
    )
    assert result.exit_code == 0
    assert '"role"' in result.stdout


def test_render_missing_required_var(prompts_dir):
    result = runner.invoke(app, ["render", "summarize", "-d", str(prompts_dir)])
    assert result.exit_code == 1


def test_render_bad_var_format(prompts_dir):
    result = runner.invoke(app, ["render", "plain", "-d", str(prompts_dir), "-v", "noequals"])
    assert result.exit_code != 0


def test_run_offline(prompts_dir, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = runner.invoke(app, ["run", "summarize", "-d", str(prompts_dir), "-v", "text=hi"])
    assert result.exit_code == 0
    assert "echo" in result.stdout.lower() or "dry run" in result.stdout.lower()


def test_run_json_offline(prompts_dir, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = runner.invoke(
        app, ["run", "plain", "-d", str(prompts_dir), "-v", "name=Sam", "--json"]
    )
    assert result.exit_code == 0
    assert '"dry_run": true' in result.stdout


def test_diff_files(prompts_dir):
    result = runner.invoke(app, ["diff", "summarize", "plain", "-d", str(prompts_dir)])
    # Different files -> exit 1 with a diff.
    assert result.exit_code == 1
    assert "summarize" in result.stdout or "plain" in result.stdout


def test_diff_identical(prompts_dir):
    result = runner.invoke(app, ["diff", "summarize", "summarize", "-d", str(prompts_dir)])
    assert result.exit_code == 0
    assert "No differences" in result.stdout


def test_diff_rendered(prompts_dir):
    result = runner.invoke(
        app,
        [
            "diff",
            "plain",
            "plain",
            "-d",
            str(prompts_dir),
            "--rendered",
            "-v",
            "name=A",
        ],
    )
    assert result.exit_code == 0


def test_snapshot_and_test(prompts_dir):
    snap = runner.invoke(
        app,
        ["snapshot", "plain", "-d", str(prompts_dir), "-v", "name=World"],
    )
    assert snap.exit_code == 0
    assert "Snapshot written" in snap.stdout

    test = runner.invoke(app, ["test", "-d", str(prompts_dir)])
    assert test.exit_code == 0
    assert "pass" in test.stdout


def test_test_detects_regression(prompts_dir):
    runner.invoke(app, ["snapshot", "plain", "-d", str(prompts_dir), "-v", "name=World"])
    # Mutate the prompt so the render changes.
    (prompts_dir / "plain.prompt").write_text(
        "---\nmodel: anthropic/claude-3-5-haiku-latest\n---\nGoodbye {{ name }}.",
        encoding="utf-8",
    )
    result = runner.invoke(app, ["test", "-d", str(prompts_dir)])
    assert result.exit_code == 1
    assert "FAIL" in result.stdout


def test_test_update(prompts_dir):
    runner.invoke(app, ["snapshot", "plain", "-d", str(prompts_dir), "-v", "name=World"])
    (prompts_dir / "plain.prompt").write_text("---\n---\nGoodbye {{ name }}.", encoding="utf-8")
    result = runner.invoke(app, ["test", "-d", str(prompts_dir), "--update"])
    assert result.exit_code == 0
    # Now passes after update.
    again = runner.invoke(app, ["test", "-d", str(prompts_dir)])
    assert again.exit_code == 0


def test_providers(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    result = runner.invoke(app, ["providers"])
    assert result.exit_code == 0
    assert "openai" in result.stdout
    assert "anthropic" in result.stdout
    assert "echo" in result.stdout
