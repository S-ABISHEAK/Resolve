import json
from unittest.mock import MagicMock

import pytest

from resolve_cli.adapters.tracker.local import LocalTracker
from resolve_cli.config import Mapping, MappingMatch, MappingRepo, RepoHostConfig, ResolveConfig
from resolve_cli.pipeline.stage0_repo import resolve_repo


def _write_ticket(tmp_path, ticket_id: str, **fields) -> None:
    payload = {
        "ticket_id": ticket_id,
        "tracker": "local",
        "project": None,
        "component": None,
        "title": "A ticket",
        "status": "To Do",
        "custom_fields": {},
        **fields,
    }
    (tmp_path / f"{ticket_id}.json").write_text(json.dumps(payload), encoding="utf-8")


def test_resolve_repo_matches_config_mapping_by_project(tmp_path):
    _write_ticket(tmp_path, "PROJ-1", project="CHECKOUT")
    tracker = LocalTracker(tmp_path)
    config = ResolveConfig(
        version=1,
        mappings=[
            Mapping(
                match=MappingMatch(tracker="local", project="CHECKOUT"),
                repo=MappingRepo(host="primary-github", slug="org/checkout-service"),
            )
        ],
    )

    result = resolve_repo("PROJ-1", config, tracker, MagicMock())

    assert result.repo_ref.host == "primary-github"
    assert result.repo_ref.slug == "org/checkout-service"
    assert result.confidence == 1.0
    assert result.resolution_method == "config-mapping-project"


def test_resolve_repo_matches_config_mapping_by_component(tmp_path):
    _write_ticket(tmp_path, "PROJ-2", component="payments")
    tracker = LocalTracker(tmp_path)
    config = ResolveConfig(
        version=1,
        mappings=[
            Mapping(
                match=MappingMatch(tracker="local", component="payments"),
                repo=MappingRepo(host="primary-github", slug="org/payments-api"),
            )
        ],
    )

    result = resolve_repo("PROJ-2", config, tracker, MagicMock())

    assert result.repo_ref.slug == "org/payments-api"
    assert result.resolution_method == "config-mapping-component"


def test_resolve_repo_falls_back_to_affected_service_custom_field(tmp_path):
    _write_ticket(tmp_path, "PROJ-3", custom_fields={"affected_service": "org/inventory-service"})
    tracker = LocalTracker(tmp_path)
    config = ResolveConfig(
        version=1,
        repos=[RepoHostConfig(name="primary-github", type="github", mcp_server="https://x", default=True)],
    )

    result = resolve_repo("PROJ-3", config, tracker, MagicMock())

    assert result.repo_ref.host == "primary-github"
    assert result.repo_ref.slug == "org/inventory-service"
    assert result.confidence == 0.6
    assert result.resolution_method == "ticket-metadata-affected-service"


def test_resolve_repo_unresolved_when_nothing_matches(tmp_path):
    _write_ticket(tmp_path, "PROJ-4")
    tracker = LocalTracker(tmp_path)
    config = ResolveConfig(version=1)

    result = resolve_repo("PROJ-4", config, tracker, MagicMock())

    assert result.confidence == 0.0
    assert result.resolution_method == "unresolved"
