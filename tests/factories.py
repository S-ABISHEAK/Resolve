"""Shared test-data builders for Resolve's Person-B-owned components."""

from __future__ import annotations

from resolve_cli.config import Policy, ResolveConfig
from resolve_cli.types import (
    Classification,
    RepoRef,
    RepoResolution,
    TicketCategory,
    TicketData,
    TicketMeta,
)


def make_config(**policy_overrides) -> ResolveConfig:
    return ResolveConfig(version=1, policy=Policy(**policy_overrides))


def make_repo_resolution(slug: str = "myrepo", host: str = "local") -> RepoResolution:
    return RepoResolution(
        repo_ref=RepoRef(host=host, slug=slug), confidence=0.9, resolution_method="config"
    )


def make_ticket_data(
    ticket_id: str = "PROJ-1",
    human_context: str = "Something broke.",
    log_content: str = "",
    title: str = "Example ticket",
) -> TicketData:
    return TicketData(
        ticket_meta=TicketMeta(
            ticket_id=ticket_id,
            tracker="jira",
            project="CHECKOUT",
            component=None,
            title=title,
            status="open",
        ),
        human_context=human_context,
        log_content=log_content,
    )


def make_classification(
    category: TicketCategory = TicketCategory.LOG_LINKED_NULL_REFERENCE,
    confidence: float = 0.9,
) -> Classification:
    return Classification(category=category, confidence=confidence)
