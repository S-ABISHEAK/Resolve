"""Typer CLI entry point (SPEC.md §7).

Command bodies are intentionally left unimplemented here — this module
only defines the command surface (`app`) referenced by the
`resolve = resolve_cli.cli:app` console script in pyproject.toml.
"""

from __future__ import annotations

import typer

app = typer.Typer(help="Resolve — Autonomous Cross-Platform Issue Resolver")


@app.command()
def init() -> None:
    """Configure MCP connections (interactive)."""
    raise NotImplementedError


@app.command()
def config() -> None:
    """Manage tracker-to-repo mappings and settings."""
    raise NotImplementedError


@app.command()
def issue(
    ticket: str = typer.Option(..., "--ticket", help="Ticket ID to resolve."),
    dry_run: bool = typer.Option(False, "--dry-run"),
    explain: bool = typer.Option(False, "--explain"),
) -> None:
    """Resolve a single ticket end-to-end."""
    raise NotImplementedError


@app.command()
def batch(
    project: str = typer.Option(None, "--project"),
    status: str = typer.Option(None, "--status"),
) -> None:
    """Process a backlog of tickets."""
    raise NotImplementedError


@app.command()
def show(ticket: str) -> None:
    """Show a run's full trace."""
    raise NotImplementedError


@app.command(name="eval")
def eval_cmd() -> None:
    """Run the evaluation harness."""
    raise NotImplementedError


if __name__ == "__main__":
    app()
