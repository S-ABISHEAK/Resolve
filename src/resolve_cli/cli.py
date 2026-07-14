"""Typer CLI entry point (SPEC.md §7).

Adapter wiring here is by-type dispatch: it only imports concrete
adapters that exist. Tracker types are wired to my adapters
(adapters/tracker/local.py, .atlassian.py, .github_issues.py); code
host types dispatch to Rohit's adapters/code/** and raise a clear error
until those land, rather than silently failing.
"""

from __future__ import annotations

import json as json_module
from dataclasses import asdict
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import RepoHostConfig, ResolveConfig, TrackerConfig, load_config
from resolve_cli.pipeline import run_pipeline
from resolve_cli.storage.sqlite import get_latest_run, get_run_history, save_run
from resolve_cli.types import RunRecord

app = typer.Typer(help="Resolve — Autonomous Cross-Platform Issue Resolver")
config_app = typer.Typer(help="Manage tracker-to-repo mappings and settings.")
app.add_typer(config_app, name="config")

DEFAULT_CONFIG_PATH = Path.home() / ".resolve" / "config.yaml"
DEFAULT_DB_PATH = Path.home() / ".resolve" / "runs.sqlite3"
LOCAL_CONFIG_PATH = Path("resolve.config.yaml")


def _resolve_config_path(explicit: Optional[Path]) -> Path:
    if explicit is not None:
        return explicit
    if LOCAL_CONFIG_PATH.exists():
        return LOCAL_CONFIG_PATH
    return DEFAULT_CONFIG_PATH


def _default_tracker_config(config: ResolveConfig) -> TrackerConfig:
    if not config.trackers:
        raise typer.BadParameter("No trackers configured. Run `resolve init` or edit resolve.config.yaml.")
    return next((t for t in config.trackers if t.default), config.trackers[0])


def _default_repo_config(config: ResolveConfig) -> RepoHostConfig:
    if not config.repos:
        raise typer.BadParameter("No code hosts configured. Run `resolve init` or edit resolve.config.yaml.")
    return next((r for r in config.repos if r.default), config.repos[0])


def _build_tracker(tracker_config: TrackerConfig) -> TrackerAdapter:
    if tracker_config.type == "local":
        from resolve_cli.adapters.tracker.local import LocalTracker

        return LocalTracker(tracker_config.mcp_server)
    if tracker_config.type == "atlassian":
        from resolve_cli.adapters.tracker.atlassian import AtlassianTracker

        return AtlassianTracker(tracker_config.mcp_server)
    if tracker_config.type == "github_issues":
        from resolve_cli.adapters.tracker.github_issues import GitHubIssuesTracker

        return GitHubIssuesTracker(tracker_config.mcp_server)
    raise typer.BadParameter(f"Unsupported tracker type: {tracker_config.type!r}")


def _build_code_host(repo_config: RepoHostConfig) -> CodeHostAdapter:
    try:
        if repo_config.type == "local":
            from resolve_cli.adapters.code.local import LocalCode

            return LocalCode(repo_config.mcp_server)
        if repo_config.type == "github":
            from resolve_cli.adapters.code.github import GitHubCode

            return GitHubCode(repo_config.mcp_server)
        if repo_config.type == "gitlab":
            from resolve_cli.adapters.code.gitlab import GitLabCode

            return GitLabCode(repo_config.mcp_server)
        if repo_config.type == "bitbucket":
            from resolve_cli.adapters.code.bitbucket import BitbucketCode

            return BitbucketCode(repo_config.mcp_server)
    except ImportError as exc:
        typer.echo(
            f"Code host adapter for type {repo_config.type!r} is not yet implemented "
            "(owned by adapters/code/**).",
            err=True,
        )
        raise typer.Exit(code=1) from exc
    raise typer.BadParameter(f"Unsupported code host type: {repo_config.type!r}")


def _print_run_summary(console: Console, record: RunRecord, explain: bool) -> None:
    console.print(f"[bold]Ticket:[/bold] {record.ticket_id}  [bold]Repo:[/bold] {record.repo}")
    if record.category:
        console.print(
            f"[bold]Category:[/bold] {record.category} "
            f"(confidence: {record.classification_confidence:.2f})"
        )
    if explain:
        for stage, seconds in record.stage_timings.items():
            console.print(f"  [dim]{stage}: {seconds:.2f}s[/dim]")
    if record.pr_url:
        console.print(f"[bold]Pull request:[/bold] {record.pr_url}")
    if record.human_handoff:
        console.print(f"[yellow]Handoff reason:[/yellow] {record.handoff_reason}")

    color = {
        "AUTONOMOUS_FIX": "green",
        "DRAFT_UNVERIFIED": "yellow",
        "HUMAN_HANDOFF": "red",
    }.get(record.outcome.value, "white")
    console.print(
        f"\nDone in {record.duration_seconds:.0f}s. "
        f"Resolution: [{color}]{record.outcome.value}[/{color}]"
    )


@app.command()
def init() -> None:
    """Configure MCP connections (interactive)."""
    console = Console()
    if DEFAULT_CONFIG_PATH.exists():
        console.print(f"Config already exists at {DEFAULT_CONFIG_PATH}")
        return

    example_path = Path(__file__).resolve().parent.parent.parent / "resolve.config.example.yaml"
    DEFAULT_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    DEFAULT_CONFIG_PATH.write_text(example_path.read_text(encoding="utf-8"), encoding="utf-8")
    console.print(f"Wrote starter config to {DEFAULT_CONFIG_PATH}. Edit it to add your trackers and repos.")


@config_app.command("set-mapping")
def config_set_mapping(
    project_or_component: str,
    repo_slug: str,
    config_path: Optional[Path] = typer.Option(None, "--config"),
) -> None:
    """Add a ticket-project-or-component to repo mapping."""
    console = Console()
    path = _resolve_config_path(config_path)
    config = load_config(path)
    tracker_name = _default_tracker_config(config).name
    repo_name = _default_repo_config(config).name

    console.print(
        f"Would map project/component {project_or_component!r} on tracker "
        f"{tracker_name!r} to {repo_name}:{repo_slug} in {path}. "
        "(Config file editing is not yet implemented — edit resolve.config.yaml directly.)"
    )


@app.command()
def issue(
    ticket: str = typer.Option(..., "--ticket", help="Ticket ID to resolve."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Do not persist the run record."),
    explain: bool = typer.Option(False, "--explain", help="Show per-stage timing."),
    json_output: bool = typer.Option(False, "--json", help="Print the run record as JSON."),
    config_path: Optional[Path] = typer.Option(None, "--config"),
) -> None:
    """Resolve a single ticket end-to-end."""
    console = Console()
    config = load_config(_resolve_config_path(config_path))
    tracker = _build_tracker(_default_tracker_config(config))
    code_host = _build_code_host(_default_repo_config(config))

    with console.status(f"Running pipeline for {ticket}..."):
        record = run_pipeline(ticket, config, tracker, code_host)

    _print_run_summary(console, record, explain=explain)

    if not dry_run:
        save_run(DEFAULT_DB_PATH, record)

    if json_output:
        print(json_module.dumps(asdict(record), default=str))


@app.command()
def batch(
    project: Optional[str] = typer.Option(None, "--project"),
    status: Optional[str] = typer.Option(None, "--status"),
    config_path: Optional[Path] = typer.Option(None, "--config"),
) -> None:
    """Process a backlog of tickets."""
    console = Console()
    config = load_config(_resolve_config_path(config_path))
    tracker = _build_tracker(_default_tracker_config(config))
    code_host = _build_code_host(_default_repo_config(config))

    query = " ".join(part for part in (project, status) if part)
    tickets = tracker.search_tickets(query)
    console.print(f"Found {len(tickets)} ticket(s) matching {query!r}.")

    for ticket_meta in tickets:
        with console.status(f"Running pipeline for {ticket_meta.ticket_id}..."):
            record = run_pipeline(ticket_meta.ticket_id, config, tracker, code_host)
        _print_run_summary(console, record, explain=False)
        save_run(DEFAULT_DB_PATH, record)


@app.command()
def show(ticket: str, history: bool = typer.Option(False, "--history", help="Show all runs, not just the latest.")) -> None:
    """Show a run's full trace."""
    console = Console()
    if history:
        records = get_run_history(DEFAULT_DB_PATH, ticket)
        if not records:
            console.print(f"No runs recorded for {ticket}.")
            raise typer.Exit(code=1)
        for record in records:
            _print_run_summary(console, record, explain=True)
            console.print("---")
        return

    record = get_latest_run(DEFAULT_DB_PATH, ticket)
    if record is None:
        console.print(f"No runs recorded for {ticket}.")
        raise typer.Exit(code=1)
    _print_run_summary(console, record, explain=True)


@app.command(name="eval")
def eval_cmd() -> None:
    """Run the evaluation harness."""
    from resolve_cli.eval.harness import run_harness

    console = Console()
    report = run_harness()
    console.print(report.to_markdown())


if __name__ == "__main__":
    app()
