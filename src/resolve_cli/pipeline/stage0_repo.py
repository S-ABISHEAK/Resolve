"""Stage 0 — Repo resolution (SPEC.md §6, Stage 0).

Goal: determine which repository the ticket maps to.

Strategy, in order (SPEC §6, Stage 0):
1. Explicit mapping from config (ticket project/component -> repo).
2. Ticket metadata (an "affected_service" custom field naming a repo
   slug under the default code host).
3. Unresolved: zero confidence, sentinel repo_ref.

Note: SPEC also describes an "org-wide code search fallback" using the
code hosting adapter. ``CodeHostAdapter.search_code`` (frozen, owned by
Rohit's adapters/code/** scope) takes a *known* ``repo_ref`` rather than
searching across an org, so that step can't be implemented against the
current adapter contract without a signature change. Flagged rather
than worked around.
"""

from __future__ import annotations

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import RepoRef, RepoResolution

_UNRESOLVED_REPO_REF = RepoRef(host="unresolved", slug="unresolved")


def _default_repo_host_name(config: ResolveConfig) -> str | None:
    default = next((r.name for r in config.repos if r.default), None)
    if default:
        return default
    return config.repos[0].name if len(config.repos) == 1 else None


def resolve_repo(
    ticket_id: str,
    config: ResolveConfig,
    tracker: TrackerAdapter,
    code_host: CodeHostAdapter,
) -> RepoResolution:
    """Resolve the repository a ticket maps to.

    Args:
        ticket_id: The tracker-native ticket identifier.
        config: The loaded Resolve configuration.
        tracker: The ticket tracker adapter for the ticket's tracker.
        code_host: The code hosting adapter to fall back to for
            org-wide code search.

    Returns:
        The resolved repo reference, confidence score, and the
        resolution method used.
    """
    ticket_meta = tracker.get_ticket(ticket_id)

    for mapping in config.mappings:
        if mapping.match.tracker and mapping.match.tracker != ticket_meta.tracker:
            continue
        if mapping.match.project and mapping.match.project == ticket_meta.project:
            return RepoResolution(
                repo_ref=RepoRef(host=mapping.repo.host, slug=mapping.repo.slug),
                confidence=1.0,
                resolution_method="config-mapping-project",
            )
        if mapping.match.component and mapping.match.component == ticket_meta.component:
            return RepoResolution(
                repo_ref=RepoRef(host=mapping.repo.host, slug=mapping.repo.slug),
                confidence=1.0,
                resolution_method="config-mapping-component",
            )

    affected_service = ticket_meta.custom_fields.get("affected_service")
    default_host = _default_repo_host_name(config)
    if affected_service and default_host:
        return RepoResolution(
            repo_ref=RepoRef(host=default_host, slug=affected_service),
            confidence=0.6,
            resolution_method="ticket-metadata-affected-service",
        )

    return RepoResolution(
        repo_ref=_UNRESOLVED_REPO_REF,
        confidence=0.0,
        resolution_method="unresolved",
    )
