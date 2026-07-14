"""Stage 1 — Fetch (SPEC.md §6, Stage 1).

Goal: pull all relevant ticket data via the ticket tracker MCP adapter.
"""

from __future__ import annotations

import re

from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.llm.client import ClaudeClient
from resolve_cli.types import Attachment, RepoResolution, TicketData

# Lines matching any of these are treated as raw log / stack-trace content
# rather than free-form human text.
_LOG_LINE_PATTERNS = [
    re.compile(r"^\s*at\s+\S+\("),  # Java / JS stack frames
    re.compile(r'^\s*File "[^"]+", line \d+'),  # Python traceback frames
    re.compile(r"Traceback \(most recent call last\)"),
    re.compile(r"^\s*\w+(\.\w+)*(Error|Exception)\b"),  # exception class names
    re.compile(r"\b[\w./\\-]+\.(py|js|ts|java|go|rb|cs):\d+\b"),  # file:line refs
    re.compile(r"^\s*\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}"),  # ISO timestamps
]

_REFINE_SCHEMA = {
    "type": "object",
    "properties": {
        "log_lines": {
            "type": "array",
            "items": {"type": "integer"},
            "description": "0-indexed line numbers (from the numbered input) that are raw log/stack-trace content, not human prose.",
        },
    },
    "required": ["log_lines"],
    "additionalProperties": False,
}

_REFINE_SYSTEM_PROMPT = (
    "You separate free-form human-written ticket text from raw log or "
    "stack-trace content. You will be given numbered lines that a regex "
    "pass did not confidently classify. Return the line numbers that are "
    "actually log/stack-trace content (timestamps, error dumps, trace "
    "fragments) rather than human prose."
)


def _regex_split(text: str) -> tuple[list[str], list[str]]:
    """Split text into (human_lines, log_lines) by matching each line against `_LOG_LINE_PATTERNS`."""
    human_lines: list[str] = []
    log_lines: list[str] = []
    for line in text.splitlines():
        if any(pattern.search(line) for pattern in _LOG_LINE_PATTERNS):
            log_lines.append(line)
        else:
            human_lines.append(line)
    return human_lines, log_lines


def _refine_with_llm(human_lines: list[str], llm_client: ClaudeClient) -> tuple[list[str], list[str]]:
    """Best-effort LLM pass to catch log content the regex pass missed.

    Only lines that still read as ambiguous (contain a colon-separated
    "word: word" shape, common to both log lines and prose) are sent, to
    keep this a lightweight secondary pass rather than a full reclassification.
    """
    candidate_indices = [
        i for i, line in enumerate(human_lines) if re.search(r"\b\w+(Error|Exception|Failed|Timeout)\b", line)
    ]
    if not candidate_indices:
        return human_lines, []

    numbered = "\n".join(f"{i}: {human_lines[i]}" for i in candidate_indices)
    try:
        result = llm_client.complete_structured(
            system=_REFINE_SYSTEM_PROMPT,
            user_content=numbered,
            schema=_REFINE_SCHEMA,
        )
    except Exception:
        return human_lines, []

    log_indices = set(result.get("log_lines", []))
    remaining_human = [line for i, line in enumerate(human_lines) if i not in log_indices]
    reclassified_logs = [human_lines[i] for i in sorted(log_indices) if i in candidate_indices]
    return remaining_human, reclassified_logs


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
    ticket_meta = tracker.get_ticket(ticket_id)

    raw_text = "\n".join([ticket_meta.description, *ticket_meta.comments])
    human_lines, log_lines = _regex_split(raw_text)

    try:
        llm_client = ClaudeClient()
        human_lines, reclassified_logs = _refine_with_llm(human_lines, llm_client)
        log_lines.extend(reclassified_logs)
    except Exception:
        pass

    get_attachments = getattr(tracker, "get_attachments", None)
    attachments: list[Attachment] = get_attachments(ticket_id) if callable(get_attachments) else []

    return TicketData(
        ticket_meta=ticket_meta,
        human_context="\n".join(human_lines).strip(),
        log_content="\n".join(log_lines).strip(),
        attachments=attachments,
    )
