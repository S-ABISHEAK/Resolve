"""Pipeline orchestrator — wires Stage 0 through Stage 6 in order.

This module is the frozen contract for how stage outputs thread into
one another and how the tri-state outcome (SPEC.md §3) is derived. The
stage bodies themselves (``resolve_cli.pipeline.stageN_*``) are stubs; this
orchestrator wiring is what both halves of the project build against.
"""

from __future__ import annotations

import time
from typing import Optional

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.pipeline.stage0_repo import resolve_repo
from resolve_cli.pipeline.stage1_fetch import fetch_ticket
from resolve_cli.pipeline.stage2_classify import classify_ticket
from resolve_cli.pipeline.stage3_locate import locate_code
from resolve_cli.pipeline.stage4_generate import generate_patch
from resolve_cli.pipeline.stage5_verify import verify_patch
from resolve_cli.pipeline.stage6_finalize import finalize
from resolve_cli.types import Outcome, RunRecord, VerificationStatus


def run_pipeline(
    ticket_id: str,
    config: ResolveConfig,
    tracker: TrackerAdapter,
    code_host: CodeHostAdapter,
) -> RunRecord:
    """Run the full Stage 0-6 pipeline for a single ticket.

    Args:
        ticket_id: The tracker-native ticket identifier.
        config: The loaded Resolve configuration.
        tracker: The ticket tracker adapter to use for this ticket.
        code_host: The code hosting adapter to use for this ticket.

    Returns:
        The machine-readable run record (SPEC.md §7.4) summarizing the
        outcome of the run.
    """
    start_time = time.monotonic()
    stage_timings: dict[str, float] = {}
    handoff_reason: Optional[str] = None

    def _timed(name, fn, *args):
        stage_start = time.monotonic()
        result = fn(*args)
        stage_timings[name] = time.monotonic() - stage_start
        return result

    repo_resolution = _timed(
        "stage0_repo", resolve_repo, ticket_id, config, tracker, code_host
    )

    ticket_data = _timed(
        "stage1_fetch", fetch_ticket, ticket_id, repo_resolution, config, tracker
    )

    classification = _timed("stage2_classify", classify_ticket, ticket_data, config)

    outcome: Outcome
    generated_patch = None
    verification_result = None

    if classification.confidence < config.policy.classification_threshold:
        outcome = Outcome.HUMAN_HANDOFF
        handoff_reason = "classification_confidence_below_threshold"
    else:
        located_code = _timed(
            "stage3_locate",
            locate_code,
            ticket_data,
            classification,
            repo_resolution,
            config,
            code_host,
        )

        if located_code.confidence < config.policy.locate_confidence_threshold:
            outcome = Outcome.HUMAN_HANDOFF
            handoff_reason = "locate_confidence_below_threshold"
        else:
            generated_patch = _timed(
                "stage4_generate",
                generate_patch,
                ticket_data,
                classification,
                located_code,
                config,
                None,
            )

            verification_result = _timed(
                "stage5_verify",
                verify_patch,
                generated_patch,
                repo_resolution,
                config,
                code_host,
            )

            retries_left = config.policy.max_retry_on_verify_fail
            while (
                verification_result.verification_status == VerificationStatus.FAIL
                and retries_left > 0
            ):
                generated_patch = _timed(
                    "stage4_generate_retry",
                    generate_patch,
                    ticket_data,
                    classification,
                    located_code,
                    config,
                    verification_result,
                )
                verification_result = _timed(
                    "stage5_verify_retry",
                    verify_patch,
                    generated_patch,
                    repo_resolution,
                    config,
                    code_host,
                )
                retries_left -= 1

            if verification_result.verification_status == VerificationStatus.PASS:
                outcome = Outcome.AUTONOMOUS_FIX
            else:
                outcome = Outcome.DRAFT_UNVERIFIED

    finalize_result = None
    if outcome != Outcome.HUMAN_HANDOFF:
        finalize_result = _timed(
            "stage6_finalize",
            finalize,
            ticket_id,
            repo_resolution,
            generated_patch,
            verification_result,
            outcome,
            config,
            tracker,
            code_host,
        )

    duration_seconds = time.monotonic() - start_time

    return RunRecord(
        ticket_id=ticket_id,
        tracker=tracker.__class__.__name__,
        repo=f"{repo_resolution.repo_ref.host}/{repo_resolution.repo_ref.slug}",
        category=classification.category.value if classification.category else None,
        classification_confidence=classification.confidence,
        outcome=outcome,
        files_changed=[],
        tests_run=verification_result.test_results.tests_run if verification_result else 0,
        tests_passed=verification_result.test_results.tests_passed if verification_result else 0,
        new_tests_added=1 if generated_patch else 0,
        pr_url=finalize_result.pr_url if finalize_result else None,
        duration_seconds=duration_seconds,
        human_handoff=outcome == Outcome.HUMAN_HANDOFF,
        handoff_reason=handoff_reason,
        stage_timings=stage_timings,
    )
