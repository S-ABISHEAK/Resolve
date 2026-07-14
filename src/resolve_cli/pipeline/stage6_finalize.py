"""Stage 6 — Finalize (SPEC.md §6, Stage 6).

Goal: land the result back on both platforms.
"""

from __future__ import annotations

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import (
    FinalizeResult,
    GeneratedPatch,
    Outcome,
    RepoResolution,
    VerificationResult,
)


def finalize(
    ticket_id: str,
    repo_resolution: RepoResolution,
    generated_patch: GeneratedPatch,
    verification_result: VerificationResult,
    outcome: Outcome,
    config: ResolveConfig,
    tracker: TrackerAdapter,
    code_host: CodeHostAdapter,
) -> FinalizeResult:
    """Open a draft PR and report back to the ticket tracker.

    Args:
        ticket_id: The tracker-native ticket identifier.
        repo_resolution: The output of Stage 0.
        generated_patch: The output of Stage 4.
        verification_result: The output of Stage 5.
        outcome: The tri-state outcome determined for this run.
        config: The loaded Resolve configuration (provides
            ``policy.auto_open_pr``, ``policy.auto_transition_ticket``,
            ``policy.in_review_status``).
        tracker: The ticket tracker adapter for the ticket's tracker.
        code_host: The code hosting adapter for the resolved repo.

    Returns:
        The final outcome, the opened pull request URL (if any), and
        whether the ticket was updated.
    """
    raise NotImplementedError
