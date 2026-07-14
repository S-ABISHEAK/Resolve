"""Hybrid retrieval — literal + semantic search combined (SPEC.md §6 Stage 3).

The fallback path for Stage 3 locate when no stack trace is present
in the ticket. Clones the resolved repo, extracts search terms from
the ticket text, runs literal search (`retrieval.ripgrep`) and
semantic search (`retrieval.embeddings`) for each term, and reranks
the merged candidates. Stage 3 only calls `hybrid_locate` — it does
not know or care which retrieval method produced a given candidate.
"""

from __future__ import annotations

import re

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.retrieval import embeddings, ripgrep
from resolve_cli.types import CodeLocation, LineRange, LocatedCode, RepoResolution, TicketData

_DEFAULT_REF = "HEAD"
_LITERAL_WEIGHT = 1.0
_SEMANTIC_WEIGHT = 0.6
_MAX_CANDIDATES = 3


def hybrid_locate(
    ticket_data: TicketData,
    repo_resolution: RepoResolution,
    code_host: CodeHostAdapter,
    context_lines: int = 5,
) -> LocatedCode:
    """Locate candidate files via combined literal + semantic search.

    Args:
        ticket_data: The output of Stage 1.
        repo_resolution: The output of Stage 0.
        code_host: The code hosting adapter for the resolved repo.
        context_lines: Lines of context to pad around each hit.

    Returns:
        Top-ranked candidate locations with an overall confidence
        derived from how strongly the terms matched.
    """
    repo_path = code_host.clone_or_fetch_repo(repo_resolution.repo_ref, _DEFAULT_REF)
    terms = _extract_search_terms(ticket_data)
    if not terms:
        return LocatedCode(files=[], confidence=0.0)

    candidates: dict[str, dict] = {}
    for term in terms:
        for match in ripgrep.search(repo_path, term):
            entry = candidates.setdefault(match.path, {"score": 0.0, "lines": [], "evidence": []})
            entry["score"] += _LITERAL_WEIGHT
            entry["lines"].append(match.line)
            entry["evidence"].append(f'literal: "{term}" -> {match.snippet}')

        for match in embeddings.semantic_search(repo_path, term):
            entry = candidates.setdefault(match.path, {"score": 0.0, "lines": [], "evidence": []})
            entry["score"] += _SEMANTIC_WEIGHT * match.score
            entry["lines"].append(match.line)
            entry["evidence"].append(f'semantic: "{term}" ~ {match.signature}')

    if not candidates:
        return LocatedCode(files=[], confidence=0.0)

    ranked = sorted(candidates.items(), key=lambda kv: kv[1]["score"], reverse=True)[:_MAX_CANDIDATES]
    max_possible = len(terms) * (_LITERAL_WEIGHT + _SEMANTIC_WEIGHT)
    top_score = ranked[0][1]["score"]
    confidence = min(0.85, top_score / max_possible) if max_possible else 0.0

    files = [
        CodeLocation(
            path=path,
            line_range=LineRange(
                start=max(1, min(info["lines"]) - context_lines),
                end=max(info["lines"]) + context_lines,
            ),
            evidence="; ".join(info["evidence"][:3]),
        )
        for path, info in ranked
    ]
    return LocatedCode(files=files, confidence=confidence)


def _extract_search_terms(ticket_data: TicketData) -> list[str]:
    terms: list[str] = []
    terms += re.findall(r'"([^"]{4,80})"', ticket_data.human_context)
    terms += re.findall(r"'([^']{4,80})'", ticket_data.human_context)
    terms += re.findall(r"\b([A-Z][a-zA-Z0-9]*(?:Error|Exception))\b", ticket_data.log_content)

    seen: set[str] = set()
    unique: list[str] = []
    for term in terms:
        if term not in seen:
            seen.add(term)
            unique.append(term)
    return unique[:5]
