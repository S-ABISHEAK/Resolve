"""Stage 1 — Fetch (SPEC.md §6, Stage 1).

Goal: pull all relevant ticket data via the ticket tracker MCP adapter.
"""

from __future__ import annotations

from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import RepoResolution, TicketData


def fetch_ticket(
    ticket_id: str,
    repo_resolution: RepoResolution,
    config: ResolveConfig,
    tracker: TrackerAdapter,
) -> TicketData:
    """Fetch and parse ticket content from the tracker.

    Args:
        ticket_id: The tracker-native ticket identifier.
        repo_resolution: The output of Stage 0.
        config: The loaded Resolve configuration.
        tracker: The ticket tracker adapter for the ticket's tracker.

    Returns:
        The parsed ticket metadata, separated human context, log
        content, and attachments.
    """
    raise NotImplementedError
