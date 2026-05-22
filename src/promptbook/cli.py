"""The ``promptbook`` command-line interface (Typer + Rich)."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict, List, Optional

import typer
from rich.console import Console
from rich.panel import Panel
from rich.syntax import Syntax
from rich.table import Table
from rich.text import Text

from . import __version__
from .book import PromptBook
from .diffing import unified_diff
from .errors import PromptbookError
from .models import Message, Prompt
from .providers import (
    API_KEY_ENV,
    known_providers,
    provider_available,
    resolve_provider,
)
from .snapshots import (
    compare_snapshot,
    snapshot_variables,
    write_snapshot,
)

app = typer.Typer(
    name="promptbook",
    help="Version, organize, and run your LLM prompts from plain files.",
    no_args_is_help=True,
    add_completion=False,
)
console = Console()
err_console = Console(stderr=True)

DEFAULT_DIR = os.environ.get("PROMPTBOOK_DIR", "prompts")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _parse_vars(pairs: Optional[List[str]]) -> Dict[str, str]:
    """Parse ``key=value`` pairs from ``--var`` options."""
    result: Dict[str, str] = {}
    for pair in pairs or []:
        if "=" not in pair:
            raise typer.BadParameter(f"Invalid --var {pair!r}; expected key=value.")
        key, value = pair.split("=", 1)
        key = key.strip()
        if not key:
            raise typer.BadParameter(f"Invalid --var {pair!r}; empty key.")
        result[key] = value
    return result


def _coerce_value(value: str):
    """Best-effort coercion of CLI string values to int/float/bool/json."""
    lowered = value.lower()
    if lowered in ("true", "false"):
        return lowered == "true"
    if value.startswith(("[", "{")):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    try:
        return int(value)
    except ValueError:
        pass
    try:
        return float(value)
    except ValueError:
        pass
    return value


def _coerce_vars(raw: Dict[str, str]) -> Dict[str, object]:
    return {k: _coerce_value(v) for k, v in raw.items()}


def _book(prompts_dir: str) -> PromptBook:
    return PromptBook(prompts_dir)


def _fail(message: str) -> None:
    err_console.print(f"[bold red]error[/]: {message}")
    raise typer.Exit(code=1)


def _render_messages_panel(messages: List[Message]) -> None:
    role_styles = {
        "system": "yellow",
        "user": "cyan",
        "assistant": "green",
    }
    for msg in messages:
        style = role_styles.get(msg.role, "white")
        console.print(
            Panel(
                Text(msg.content),
                title=f"[bold {style}]{msg.role}[/]",
                border_style=style,
                expand=True,
            )
        )


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"promptbook {__version__}")
        raise typer.Exit()


@app.callback()
def _main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        help="Show the version and exit.",
        callback=_version_callback,
        is_eager=True,
    ),
) -> None:
    """promptbook — prompts as code."""


# --------------------------------------------------------------------------- #
# list
# --------------------------------------------------------------------------- #
@app.command("list")
def list_prompts(
    prompts_dir: str = typer.Option(
        DEFAULT_DIR, "--prompts-dir", "-d", help="Directory of .prompt files."
    ),
    as_json: bool = typer.Option(False, "--json", help="Output JSON."),
) -> None:
    """List all prompts in the prompt directory."""
    book = _book(prompts_dir)
    prompts = book.all()

    if as_json:
        payload = [
            {
                "name": p.name,
                "model": p.model,
                "description": p.description,
                "variables": sorted(p.variables),
            }
            for p in prompts
        ]
        console.print_json(data=payload)
        return

    if not prompts:
        err_console.print(f"[yellow]No .prompt files found in[/] [bold]{Path(prompts_dir)}[/].")
        err_console.print("Create one, e.g. [bold]prompts/hello.prompt[/].")
        return

    table = Table(title=f"Prompts in {prompts_dir}", show_lines=False)
    table.add_column("Name", style="bold cyan", no_wrap=True)
    table.add_column("Model", style="magenta")
    table.add_column("Vars", style="green")
    table.add_column("Description", style="white")
    for p in prompts:
        table.add_row(
            p.name,
            p.model or "-",
            ", ".join(sorted(p.variables)) or "-",
            p.description or "-",
        )
    console.print(table)


# --------------------------------------------------------------------------- #
# show
# --------------------------------------------------------------------------- #
@app.command("show")
def show_prompt(
    name: str = typer.Argument(..., help="Prompt name."),
    prompts_dir: str = typer.Option(DEFAULT_DIR, "--prompts-dir", "-d"),
    raw: bool = typer.Option(False, "--raw", help="Print the raw file contents."),
) -> None:
    """Show a prompt's metadata, declared variables, and template body."""
    book = _book(prompts_dir)
    try:
        prompt = book.get(name)
    except PromptbookError as exc:
        _fail(str(exc))
        return

    if raw and prompt.path:
        console.print(Syntax(prompt.path.read_text(encoding="utf-8"), "yaml", theme="ansi_dark"))
        return

    meta = Table.grid(padding=(0, 2))
    meta.add_column(style="bold")
    meta.add_column()
    meta.add_row("Name", prompt.name)
    meta.add_row("Model", prompt.model or "-")
    meta.add_row("Description", prompt.description or "-")
    if prompt.params:
        meta.add_row("Params", json.dumps(prompt.params))
    if prompt.tags:
        meta.add_row("Tags", ", ".join(prompt.tags))
    console.print(Panel(meta, title="[bold]Prompt[/]", border_style="cyan"))

    if prompt.variables:
        vtable = Table(title="Variables")
        vtable.add_column("Name", style="bold green")
        vtable.add_column("Required")
        vtable.add_column("Default")
        vtable.add_column("Description")
        for var in prompt.variables.values():
            vtable.add_row(
                var.name,
                "yes" if var.required else "no",
                "-" if var.default is None else repr(var.default),
                var.description or "-",
            )
        console.print(vtable)

    console.print(Panel(Text(prompt.body.strip()), title="Body", border_style="dim"))


# --------------------------------------------------------------------------- #
# render
# --------------------------------------------------------------------------- #
@app.command("render")
def render_cmd(
    name: str = typer.Argument(..., help="Prompt name."),
    var: Optional[List[str]] = typer.Option(
        None, "--var", "-v", help="Variable as key=value (repeatable)."
    ),
    prompts_dir: str = typer.Option(DEFAULT_DIR, "--prompts-dir", "-d"),
    as_json: bool = typer.Option(False, "--json", help="Output messages as JSON."),
) -> None:
    """Render a prompt's template into chat messages."""
    book = _book(prompts_dir)
    variables = _coerce_vars(_parse_vars(var))
    try:
        prompt = book.get(name)
        messages = prompt.render(**variables)
    except PromptbookError as exc:
        _fail(str(exc))
        return

    if as_json:
        console.print_json(data=[m.to_dict() for m in messages])
        return

    _render_messages_panel(messages)


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #
@app.command("run")
def run_cmd(
    name: str = typer.Argument(..., help="Prompt name."),
    var: Optional[List[str]] = typer.Option(
        None, "--var", "-v", help="Variable as key=value (repeatable)."
    ),
    prompts_dir: str = typer.Option(DEFAULT_DIR, "--prompts-dir", "-d"),
    offline: bool = typer.Option(
        False, "--offline", help="Force the offline echo provider (no API call)."
    ),
    as_json: bool = typer.Option(False, "--json", help="Output the full result as JSON."),
) -> None:
    """Render a prompt and run it against its provider.

    Falls back to a deterministic offline echo when no API key is configured,
    so this command always works — even with no credentials.
    """
    book = _book(prompts_dir)
    variables = _coerce_vars(_parse_vars(var))
    try:
        prompt = book.get(name)
        messages = prompt.render(**variables)
        provider = resolve_provider(prompt.provider, force_offline=offline)
        result = provider.complete(prompt, messages)
    except PromptbookError as exc:
        _fail(str(exc))
        return

    if as_json:
        console.print_json(
            data={
                "model": result.model,
                "provider": result.provider,
                "dry_run": result.dry_run,
                "text": result.text,
                "usage": result.usage,
            }
        )
        return

    if result.dry_run:
        err_console.print(
            "[yellow]dry run[/] — no live API call was made (set an API key to run for real)."
        )
    console.print(
        Panel(
            Text(result.text),
            title=f"[bold green]{result.provider}:{result.model}[/]",
            border_style="green",
        )
    )


# --------------------------------------------------------------------------- #
# diff
# --------------------------------------------------------------------------- #
def _print_diff(diff: str) -> None:
    if not diff:
        console.print("[green]No differences.[/]")
        return
    for line in diff.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            console.print(Text(line, style="green"))
        elif line.startswith("-") and not line.startswith("---"):
            console.print(Text(line, style="red"))
        elif line.startswith("@@"):
            console.print(Text(line, style="cyan"))
        else:
            console.print(Text(line, style="dim"))


@app.command("diff")
def diff_cmd(
    a: str = typer.Argument(..., help="First prompt name or .prompt path."),
    b: str = typer.Argument(..., help="Second prompt name or .prompt path."),
    prompts_dir: str = typer.Option(DEFAULT_DIR, "--prompts-dir", "-d"),
    rendered: bool = typer.Option(
        False, "--rendered", help="Diff rendered output instead of file source."
    ),
    var: Optional[List[str]] = typer.Option(
        None, "--var", "-v", help="Variables used when --rendered (key=value)."
    ),
) -> None:
    """Diff two prompts (file source by default, or rendered output)."""

    def _load(ref: str) -> Prompt:
        path = Path(ref)
        if path.is_file():
            return Prompt.from_file(path)
        return _book(prompts_dir).get(ref)

    try:
        pa = _load(a)
        pb = _load(b)
        if rendered:
            variables = _coerce_vars(_parse_vars(var))
            text_a = pa.render_text(**variables)
            text_b = pb.render_text(**variables)
        else:
            text_a = pa.path.read_text(encoding="utf-8") if pa.path else pa.body
            text_b = pb.path.read_text(encoding="utf-8") if pb.path else pb.body
    except PromptbookError as exc:
        _fail(str(exc))
        return

    diff = unified_diff(text_a, text_b, a_label=a, b_label=b)
    _print_diff(diff)
    if diff:
        raise typer.Exit(code=1)


# --------------------------------------------------------------------------- #
# snapshot
# --------------------------------------------------------------------------- #
@app.command("snapshot")
def snapshot_cmd(
    name: str = typer.Argument(..., help="Prompt name."),
    var: Optional[List[str]] = typer.Option(
        None, "--var", "-v", help="Variable as key=value (repeatable)."
    ),
    prompts_dir: str = typer.Option(DEFAULT_DIR, "--prompts-dir", "-d"),
    run: bool = typer.Option(
        False, "--run", help="Also record provider output (offline echo if no key)."
    ),
) -> None:
    """Record a snapshot of a prompt's rendered output for regression testing."""
    book = _book(prompts_dir)
    variables = _coerce_vars(_parse_vars(var))
    try:
        prompt = book.get(name)
        messages = prompt.render(**variables)
        output = None
        if run:
            provider = resolve_provider(prompt.provider)
            output = provider.complete(prompt, messages).text
        path = write_snapshot(prompts_dir, prompt, variables, messages, output=output)
    except PromptbookError as exc:
        _fail(str(exc))
        return

    console.print(f"[green]Snapshot written:[/] {path}")


# --------------------------------------------------------------------------- #
# test
# --------------------------------------------------------------------------- #
@app.command("test")
def test_cmd(
    prompts_dir: str = typer.Option(DEFAULT_DIR, "--prompts-dir", "-d"),
    update: bool = typer.Option(
        False, "--update", "-u", help="Rewrite snapshots instead of failing."
    ),
) -> None:
    """Re-render prompts and compare against recorded snapshots."""
    book = _book(prompts_dir)
    prompts = book.all()
    if not prompts:
        err_console.print("[yellow]No prompts to test.[/]")
        raise typer.Exit(code=0)

    table = Table(title="Snapshot tests")
    table.add_column("Prompt", style="bold")
    table.add_column("Status")

    failures = 0
    tested = 0
    from .snapshots import load_snapshot

    for prompt in prompts:
        variables = snapshot_variables(prompts_dir, prompt.name)
        if load_snapshot(prompts_dir, prompt.name) is None:
            table.add_row(prompt.name, "[dim]no snapshot[/]")
            continue

        tested += 1
        try:
            messages = prompt.render(**variables)
        except PromptbookError as exc:
            table.add_row(prompt.name, f"[red]render error: {exc}[/]")
            failures += 1
            continue

        result = compare_snapshot(prompts_dir, prompt, messages)
        if result.ok:
            table.add_row(prompt.name, "[green]pass[/]")
        elif update:
            write_snapshot(prompts_dir, prompt, variables, messages)
            table.add_row(prompt.name, "[yellow]updated[/]")
        else:
            failures += 1
            table.add_row(prompt.name, "[red]FAIL[/]")
            console.print(table)
            console.print(f"\n[bold red]Mismatch in {prompt.name}:[/]")
            _print_diff(result.diff)
            table = Table(title="Snapshot tests")
            table.add_column("Prompt", style="bold")
            table.add_column("Status")

    console.print(table)
    if tested == 0:
        err_console.print(
            "[yellow]No snapshots found.[/] Create one with "
            "[bold]promptbook snapshot NAME --var ...[/]"
        )
    if failures and not update:
        err_console.print(f"[bold red]{failures} snapshot(s) failed.[/]")
        raise typer.Exit(code=1)
    if tested and not failures:
        console.print(f"[bold green]All {tested} snapshot(s) passed.[/]")


# --------------------------------------------------------------------------- #
# providers
# --------------------------------------------------------------------------- #
@app.command("providers")
def providers_cmd() -> None:
    """Show known providers and whether their API key is configured."""
    table = Table(title="Providers")
    table.add_column("Provider", style="bold cyan")
    table.add_column("API key env")
    table.add_column("Configured")
    for name in known_providers():
        env = API_KEY_ENV.get(name, "-")
        ok = provider_available(name)
        table.add_row(
            name,
            env,
            "[green]yes[/]" if ok else "[yellow]no (offline)[/]",
        )
    table.add_row("echo", "-", "[green]always[/]")
    console.print(table)


def main() -> None:  # console-script entry point
    app()


if __name__ == "__main__":  # pragma: no cover
    main()
