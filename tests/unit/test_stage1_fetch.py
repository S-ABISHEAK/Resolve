import json
from unittest.mock import MagicMock, patch

import pytest

from resolve_cli.adapters.tracker.local import LocalTracker
from resolve_cli.pipeline.stage1_fetch import fetch_ticket
from resolve_cli.types import RepoRef, RepoResolution


@pytest.fixture
def fixtures_dir(tmp_path):
    (tmp_path / "PROJ-1.json").write_text(
        json.dumps(
            {
                "ticket_id": "PROJ-1",
                "tracker": "local",
                "project": "CHECKOUT",
                "component": "checkout",
                "title": "Null pointer on checkout",
                "status": "To Do",
                "description": (
                    "Customers report a crash when the cart is empty.\n"
                    "Traceback (most recent call last):\n"
                    '  File "checkout.py", line 42\n'
                    "NullPointerException: cart is null\n"
                    "This started happening after yesterday's deploy."
                ),
                "comments": [],
                "custom_fields": {},
                "attachments": [{"filename": "trace.log", "content_type": "text/plain"}],
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture
def repo_resolution():
    return RepoResolution(
        repo_ref=RepoRef(host="primary-github", slug="org/checkout-service"),
        confidence=0.9,
        resolution_method="config-mapping",
    )


@patch("resolve_cli.pipeline.stage1_fetch.ClaudeClient")
def test_fetch_ticket_splits_log_from_human_text(mock_claude_cls, fixtures_dir, repo_resolution):
    mock_claude_cls.side_effect = RuntimeError("no api key in test env")
    tracker = LocalTracker(fixtures_dir)

    result = fetch_ticket("PROJ-1", repo_resolution, config=None, tracker=tracker)

    assert "Customers report a crash" in result.human_context
    assert "started happening after yesterday" in result.human_context
    assert "Traceback (most recent call last):" in result.log_content
    assert "NullPointerException" in result.log_content
    assert "Customers report" not in result.log_content
    assert len(result.attachments) == 1
    assert result.attachments[0].filename == "trace.log"


@patch("resolve_cli.pipeline.stage1_fetch.ClaudeClient")
def test_fetch_ticket_uses_llm_refinement_when_available(mock_claude_cls, fixtures_dir, repo_resolution):
    mock_instance = MagicMock()
    mock_claude_cls.return_value = mock_instance
    mock_instance.complete_structured.return_value = {"log_lines": []}

    tracker = LocalTracker(fixtures_dir)
    result = fetch_ticket("PROJ-1", repo_resolution, config=None, tracker=tracker)

    assert result.ticket_meta.ticket_id == "PROJ-1"
