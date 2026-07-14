"""Stage 3 — Locate (SPEC.md §6, Stage 3).

Goal: isolate the exact code location(s) implicated by the ticket.
"""

from __future__ import annotations

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import Classification, LocatedCode, RepoResolution, TicketData


def locate_code(
    ticket_data: TicketData,
    classification: Classification,
    repo_resolution: RepoResolution,
    config: ResolveConfig,
    code_host: CodeHostAdapter,
) -> LocatedCode:
    """Locate the code implicated by the ticket.

    Args:
        ticket_data: The output of Stage 1.
        classification: The output of Stage 2.
        repo_resolution: The output of Stage 0.
        config: The loaded Resolve configuration (provides
            ``policy.locate_confidence_threshold``).
        code_host: The code hosting adapter for the resolved repo.

    Returns:
        Candidate file locations with evidence, and an overall
        confidence score.
    """
    raise NotImplementedError
