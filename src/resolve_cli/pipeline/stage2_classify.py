"""Stage 2 — Classify (SPEC.md §6, Stage 2).

Goal: decide whether the ticket falls into one of the supported
categories, and with what confidence.
"""

from __future__ import annotations

from pathlib import Path

from resolve_cli.config import ResolveConfig
from resolve_cli.llm.client import ClaudeClient
from resolve_cli.types import Classification, TicketCategory, TicketData

_PROMPT_PATH = Path(__file__).resolve().parent.parent / "llm" / "prompts" / "classify.md"

# Sentinel returned by the model when no supported category applies.
_NONE_SENTINEL = "none"


def _build_schema(enabled_categories: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "category": {
                "type": "string",
                "enum": [*enabled_categories, _NONE_SENTINEL],
            },
            "confidence": {"type": "number"},
        },
        "required": ["category", "confidence"],
        "additionalProperties": False,
    }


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
    enabled_categories = list(config.enabled_categories) or [c.value for c in TicketCategory]

    system_prompt = _PROMPT_PATH.read_text(encoding="utf-8")
    user_content = (
        f"Ticket title: {ticket_data.ticket_meta.title}\n\n"
        f"Human context:\n{ticket_data.human_context}\n\n"
        f"Log/stack-trace content:\n{ticket_data.log_content}"
    )

    client = ClaudeClient()
    result = client.complete_structured(
        system=system_prompt,
        user_content=user_content,
        schema=_build_schema(enabled_categories),
    )

    category_str = result["category"]
    category = None if category_str == _NONE_SENTINEL else TicketCategory(category_str)
    confidence = float(result["confidence"])

    return Classification(category=category, confidence=confidence)
