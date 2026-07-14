"""Stage 2 — Classify (SPEC.md §6, Stage 2).

Goal: decide whether the ticket falls into one of the supported
categories, and with what confidence.
"""

from __future__ import annotations

from resolve_cli.config import ResolveConfig
from resolve_cli.types import Classification, TicketData


def classify_ticket(
    ticket_data: TicketData,
    config: ResolveConfig,
) -> Classification:
    """Classify a ticket into a supported category, or none.

    Args:
        ticket_data: The output of Stage 1.
        config: The loaded Resolve configuration (provides
            ``policy.classification_threshold`` and
            ``enabled_categories``).

    Returns:
        The predicted category (or ``None`` if no supported category
        applies) and a confidence score in ``[0.0, 1.0]``.
    """
    raise NotImplementedError
