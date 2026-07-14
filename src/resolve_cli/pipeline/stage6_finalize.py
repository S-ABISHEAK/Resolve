"""Stage 6 — Finalize (SPEC.md §6, Stage 6).

Goal: land the result back on both platforms.
"""

from __future__ import annotations

import re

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

_DEFAULT_BASE_REF = "HEAD"
_BRANCH_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")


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
    pr_url = None
    if config.policy.auto_open_pr:
        branch = _branch_name(ticket_id)
        commit_message = f"Resolve: fix {ticket_id}"
        combined_diff = "\n".join(
            part for part in (generated_patch.diff, generated_patch.new_tests) if part.strip()
        )

        code_host.commit_and_push(
            repo_resolution.repo_ref, branch, _DEFAULT_BASE_REF, combined_diff, commit_message
        )

        pr_title = f"[Resolve] Fix {ticket_id}"
        pr_body = _build_pr_body(ticket_id, generated_patch, verification_result, outcome)
        # SPEC §12: PRs are always opened as drafts. Resolve never merges,
        # regardless of how confident the verification result is.
        pr_url = code_host.open_pull_request(
            repo_resolution.repo_ref, branch, pr_title, pr_body, True
        )

    comment_body = _build_ticket_comment(pr_url, verification_result, outcome)
    tracker.add_comment(ticket_id, comment_body)
    ticket_updated = True

    if outcome == Outcome.AUTONOMOUS_FIX and config.policy.auto_transition_ticket:
        tracker.transition_ticket(ticket_id, config.policy.in_review_status)

    return FinalizeResult(outcome=outcome, pr_url=pr_url, ticket_updated=ticket_updated)


def _branch_name(ticket_id: str) -> str:
    slug = _BRANCH_SLUG_RE.sub("-", ticket_id).strip("-").lower()
    return f"resolve/{slug}"


def _build_pr_body(
    ticket_id: str,
    generated_patch: GeneratedPatch,
    verification_result: VerificationResult,
    outcome: Outcome,
) -> str:
    results = verification_result.test_results
    lines = [
        f"Resolves ticket **{ticket_id}**. Opened as a draft — human review required before merge.",
        "",
        "## What changed and why",
        generated_patch.rationale,
        "",
        "## Verification",
        f"- Status: {verification_result.verification_status.value}",
        f"- Tests: {results.tests_passed}/{results.tests_run} passed",
    ]
    if verification_result.container_log_url:
        lines.append(f"- Container log: {verification_result.container_log_url}")
    if outcome == Outcome.DRAFT_UNVERIFIED:
        lines += [
            "",
            "**Verification was inconclusive.** This patch has not been proven to pass the "
            "full test suite plus its own regression test — review carefully before merging.",
        ]
    return "\n".join(lines)


def _build_ticket_comment(
    pr_url: str | None,
    verification_result: VerificationResult,
    outcome: Outcome,
) -> str:
    results = verification_result.test_results
    if pr_url:
        lines = [f"Resolve opened a draft pull request: {pr_url}"]
    else:
        lines = ["Resolve generated a fix for this ticket, but PR creation is disabled by policy."]

    lines.append(
        f"Verification: {verification_result.verification_status.value} "
        f"({results.tests_passed}/{results.tests_run} tests passed)."
    )

    if outcome == Outcome.AUTONOMOUS_FIX:
        lines.append("All tests passed. This PR is ready for review.")
    else:
        lines.append("Verification was inconclusive — human review is required before merging.")

    return " ".join(lines)
