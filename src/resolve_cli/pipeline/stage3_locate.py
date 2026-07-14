"""Stage 3 — Locate (SPEC.md §6, Stage 3).

Goal: isolate the exact code location(s) implicated by the ticket.

Build order (SPEC §14 step 5): the easy path — a stack trace with
file/line already present in the ticket's log content — is
implemented first and confirmed against the resolved repo. Hybrid
retrieval (literal + semantic search, via ``resolve_cli.retrieval``)
is the fallback when no stack trace is present or none of its
locations resolve to a real file.
"""

from __future__ import annotations

import re

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import (
    Classification,
    CodeLocation,
    LineRange,
    LocatedCode,
    RepoResolution,
    TicketData,
)

_DEFAULT_REF = "HEAD"
_CONTEXT_LINES = 5
_STACK_TRACE_CONFIDENCE = 0.9

# Python traceback frames: File "path/to/file.py", line 123, in func
_PYTHON_TRACEBACK_RE = re.compile(r'File "(?P<path>[^"]+)", line (?P<line>\d+)')

# Generic "path/to/file.ext:123" or "path/to/file.ext line 123" seen in
# Java/JS/Go/Rust stack traces and the SPEC §7.2 example UX transcript.
_GENERIC_FILE_LINE_RE = re.compile(
    r"(?P<path>[\w./-]+\.(?:py|js|jsx|ts|tsx|java|go|rb|rs|c|cpp|h|hpp|cs))"
    r"[:#]\s*(?:line\s*)?(?P<line>\d+)"
)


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
    stack_trace_hits = _extract_stack_trace_locations(ticket_data.log_content)
    confirmed = _confirm_locations(stack_trace_hits, repo_resolution, code_host)
    if confirmed:
        return LocatedCode(files=confirmed, confidence=_STACK_TRACE_CONFIDENCE)

    from resolve_cli.retrieval.hybrid import hybrid_locate

    return hybrid_locate(ticket_data, repo_resolution, code_host, context_lines=_CONTEXT_LINES)


def _extract_stack_trace_locations(log_content: str) -> list[tuple[str, int, str]]:
    hits: list[tuple[str, int, str]] = []
    for pattern in (_PYTHON_TRACEBACK_RE, _GENERIC_FILE_LINE_RE):
        for match in pattern.finditer(log_content):
            hits.append((match.group("path"), int(match.group("line")), match.group(0)))

    seen: set[tuple[str, int]] = set()
    deduped: list[tuple[str, int, str]] = []
    for path, line, snippet in hits:
        key = (path, line)
        if key in seen:
            continue
        seen.add(key)
        deduped.append((path, line, snippet))
    return deduped


def _confirm_locations(
    hits: list[tuple[str, int, str]],
    repo_resolution: RepoResolution,
    code_host: CodeHostAdapter,
) -> list[CodeLocation]:
    confirmed: list[CodeLocation] = []
    for path, line, snippet in hits:
        try:
            content = code_host.get_file(repo_resolution.repo_ref, path, _DEFAULT_REF)
        except FileNotFoundError:
            continue
        start = max(1, line - _CONTEXT_LINES)
        end = line + _CONTEXT_LINES
        evidence = _build_evidence(f"stack trace: {snippet}", content, start, end)
        confirmed.append(
            CodeLocation(path=path, line_range=LineRange(start=start, end=end), evidence=evidence)
        )
    return confirmed


def _build_evidence(note: str, file_content: str, start: int, end: int) -> str:
    """Combine a provenance note with the actual source excerpt.

    Stage 4 (generate_patch) has no `code_host` of its own — by
    frozen-contract design it only receives `LocatedCode`. Embedding
    the real source lines here is what lets Stage 4 write a patch
    against actual code instead of a bare snippet.
    """
    lines = file_content.splitlines()
    excerpt_lines = lines[max(0, start - 1) : end]
    numbered = "\n".join(f"{start + i}: {line}" for i, line in enumerate(excerpt_lines))
    return f"{note}\n\n```\n{numbered}\n```"
