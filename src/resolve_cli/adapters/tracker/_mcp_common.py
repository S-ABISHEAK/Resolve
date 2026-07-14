"""Shared MCP client plumbing for tracker adapters.

Real tracker adapters (Atlassian, GitHub Issues, ...) all talk to a
remote MCP server the same way: connect over Streamable HTTP, open a
session, call a tool, tear the connection down. This module holds that
plumbing so each adapter only needs to know its own tool names and how
to shape arguments/results.

Async bridging: the ``mcp`` SDK is async-only; ``TrackerAdapter`` is a
synchronous interface (SPEC §5.3), so each call opens a connection,
performs one tool call, and closes it via ``asyncio.run``. This is not
connection-pooled — acceptable for a CLI tool invoked per-ticket, but a
candidate for a persistent-session optimization later.
"""

from __future__ import annotations

import asyncio
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from resolve_cli.types import TicketMeta


async def _async_call_tool(server_url: str, tool_name: str, arguments: dict[str, Any]) -> Any:
    async with streamablehttp_client(server_url) as (read, write, _get_session_id):
        async with ClientSession(read, write) as session:
            await session.initialize()
            result = await session.call_tool(tool_name, arguments)
            if result.isError:
                raise RuntimeError(f"MCP tool {tool_name!r} returned an error: {result.content}")
            return result.content


def call_tool(server_url: str, tool_name: str, arguments: dict[str, Any]) -> Any:
    """Call a single MCP tool on a remote server and return its content.

    Args:
        server_url: The MCP server's Streamable HTTP endpoint.
        tool_name: The tool to invoke.
        arguments: JSON-serializable arguments for the tool call.

    Returns:
        The tool result's content (typically a list of MCP content
        blocks; adapters are responsible for parsing their own shape).
    """
    return asyncio.run(_async_call_tool(server_url, tool_name, arguments))


def first_text(content) -> str:
    """Return the first text block's content from an MCP tool result."""
    for block in content:
        text = getattr(block, "text", None)
        if text is not None:
            return text
    raise ValueError("MCP tool result contained no text content")


def to_ticket_meta(raw: dict[str, Any], default_tracker: str) -> TicketMeta:
    """Parse a JSON ticket payload into TicketMeta.

    Assumes the MCP server's ``get_ticket``/``search_tickets`` tools
    return JSON already shaped like ``TicketMeta``'s fields.
    """
    return TicketMeta(
        ticket_id=str(raw["ticket_id"]),
        tracker=raw.get("tracker", default_tracker),
        project=raw.get("project"),
        component=raw.get("component"),
        title=raw.get("title", ""),
        status=raw.get("status", ""),
        custom_fields=raw.get("custom_fields", {}),
        description=raw.get("description", ""),
        comments=list(raw.get("comments", [])),
    )
