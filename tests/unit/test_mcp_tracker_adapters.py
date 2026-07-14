import json
from types import SimpleNamespace
from unittest.mock import patch

from resolve_cli.adapters.tracker.atlassian import AtlassianTracker
from resolve_cli.adapters.tracker.github_issues import GitHubIssuesTracker


def _text_content(payload) -> list:
    return [SimpleNamespace(text=json.dumps(payload))]


@patch("resolve_cli.adapters.tracker.github_issues.call_tool")
def test_github_issues_get_ticket_parses_result(mock_call_tool):
    mock_call_tool.return_value = _text_content(
        {
            "ticket_id": "42",
            "project": "checkout",
            "component": None,
            "title": "Bug",
            "status": "open",
            "description": "Something broke",
            "comments": ["first"],
            "custom_fields": {"affected_service": "checkout-service"},
        }
    )

    tracker = GitHubIssuesTracker("https://mcp.github.com/example")
    ticket = tracker.get_ticket("42")

    assert ticket.ticket_id == "42"
    assert ticket.tracker == "github_issues"
    assert ticket.description == "Something broke"
    assert ticket.comments == ["first"]
    mock_call_tool.assert_called_once_with(
        "https://mcp.github.com/example", "get_ticket", {"ticket_id": "42"}
    )


@patch("resolve_cli.adapters.tracker.github_issues.call_tool")
def test_github_issues_search_tickets_parses_list(mock_call_tool):
    mock_call_tool.return_value = _text_content(
        [
            {"ticket_id": "1", "project": "p", "component": None, "title": "a", "status": "open"},
            {"ticket_id": "2", "project": "p", "component": None, "title": "b", "status": "open"},
        ]
    )

    tracker = GitHubIssuesTracker("https://mcp.github.com/example")
    results = tracker.search_tickets("bug")

    assert [t.ticket_id for t in results] == ["1", "2"]


@patch("resolve_cli.adapters.tracker.atlassian.call_tool")
def test_atlassian_add_comment_calls_tool_with_expected_args(mock_call_tool):
    tracker = AtlassianTracker("https://mcp.atlassian.com/example")
    tracker.add_comment("PROJ-1", "hello")

    mock_call_tool.assert_called_once_with(
        "https://mcp.atlassian.com/example",
        "add_comment",
        {"ticket_id": "PROJ-1", "body": "hello"},
    )


@patch("resolve_cli.adapters.tracker.atlassian.call_tool")
def test_atlassian_transition_ticket_calls_tool_with_expected_args(mock_call_tool):
    tracker = AtlassianTracker("https://mcp.atlassian.com/example")
    tracker.transition_ticket("PROJ-1", "In Review")

    mock_call_tool.assert_called_once_with(
        "https://mcp.atlassian.com/example",
        "transition_ticket",
        {"ticket_id": "PROJ-1", "target_status": "In Review"},
    )
