"""Stage 0 — Repo resolution (SPEC.md §6, Stage 0).

Goal: determine which repository the ticket maps to.
"""

from __future__ import annotations

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import RepoResolution


def resolve_repo(
    ticket_id: str,
    config: ResolveConfig,
    tracker: TrackerAdapter,
    code_host: CodeHostAdapter,
) -> RepoResolution:
    """Resolve the repository a ticket maps to.

    Args:
        ticket_id: The tracker-native ticket identifier.
        config: The loaded Resolve configuration.
        tracker: The ticket tracker adapter for the ticket's tracker.
        code_host: The code hosting adapter to fall back to for
            org-wide code search.

    Returns:
        The resolved repo reference, confidence score, and the
        resolution method used.
    """
    raise NotImplementedError
