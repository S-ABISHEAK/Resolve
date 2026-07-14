"""Stage 4 — Generate (SPEC.md §6, Stage 4).

Goal: produce a minimal patch and a regression test.
"""

from __future__ import annotations

from typing import Optional

from resolve_cli.config import ResolveConfig
from resolve_cli.types import (
    Classification,
    GeneratedPatch,
    LocatedCode,
    TicketData,
    VerificationResult,
)


def generate_patch(
    ticket_data: TicketData,
    classification: Classification,
    located_code: LocatedCode,
    config: ResolveConfig,
    previous_attempt: Optional[VerificationResult] = None,
) -> GeneratedPatch:
    """Generate a minimal patch and regression test for the ticket.

    Args:
        ticket_data: The output of Stage 1.
        classification: The output of Stage 2.
        located_code: The output of Stage 3.
        config: The loaded Resolve configuration.
        previous_attempt: The prior Stage 5 verification result, when
            this call is a retry fed back after a failed verification
            (SPEC §6, Stage 5). ``None`` on the first attempt.

    Returns:
        A well-formed unified diff, the new regression test(s), and a
        rationale for the change.
    """
    raise NotImplementedError
