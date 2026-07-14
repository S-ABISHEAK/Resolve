"""Atlassian (Jira) tracker adapter, via the official Atlassian MCP Server
(SPEC §5.1).

Assumes the connected MCP server exposes tools named ``get_ticket``,
``add_comment``, ``transition_ticket``, and ``search_tickets`` that
return/accept JSON shaped like ``TicketMeta`` (see
``adapters/tracker/_mcp_common.py`` for the exact parsing assumption).
Adjust the tool names/argument shapes here once tested against a real
Atlassian MCP Server deployment — this is a first pass, not a verified
integration.
"""

from __future__ import annotations

import json

from resolve_cli.adapters.tracker._mcp_common import call_tool, first_text, to_ticket_meta
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.types import TicketMeta

_TRACKER_NAME = "atlassian"


class AtlassianTracker(TrackerAdapter):
    """TrackerAdapter backed by the Atlassian (Jira) MCP Server."""

    def __init__(self, mcp_server_url: str):
        self.mcp_server_url = mcp_server_url

    def get_ticket(self, ticket_id: str) -> TicketMeta:
        content = call_tool(self.mcp_server_url, "get_ticket", {"ticket_id": ticket_id})
        return to_ticket_meta(json.loads(first_text(content)), _TRACKER_NAME)

    def add_comment(self, ticket_id: str, body: str) -> None:
        call_tool(self.mcp_server_url, "add_comment", {"ticket_id": ticket_id, "body": body})

    def transition_ticket(self, ticket_id: str, target_status: str) -> None:
        call_tool(
            self.mcp_server_url,
            "transition_ticket",
            {"ticket_id": ticket_id, "target_status": target_status},
        )

    def search_tickets(self, query: str) -> list[TicketMeta]:
        content = call_tool(self.mcp_server_url, "search_tickets", {"query": query})
        raw_results = json.loads(first_text(content))
        return [to_ticket_meta(raw, _TRACKER_NAME) for raw in raw_results]
