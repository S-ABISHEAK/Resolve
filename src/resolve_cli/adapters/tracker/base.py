"""TrackerAdapter interface — the contract for ticket tracker adapters.

Every ticket tracker adapter (Atlassian, Zendesk, Linear, GitHub Issues,
GitLab Issues, etc.) must implement this interface via calls to its
underlying MCP server. See SPEC.md §5.3.
"""

from __future__ import annotations

from abc import ABC, abstractmethod

from resolve_cli.types import TicketMeta


class TrackerAdapter(ABC):
    """Abstract base class for ticket tracker adapters."""

    @abstractmethod
    def get_ticket(self, ticket_id: str) -> TicketMeta:
        """Return structured ticket data.

        Args:
            ticket_id: The tracker-native identifier for the ticket
                (e.g. "PROJ-4022").

        Returns:
            Structured ticket data including title, description,
            comments, attachments, custom fields, and status.
        """
        raise NotImplementedError

    @abstractmethod
    def add_comment(self, ticket_id: str, body: str) -> None:
        """Post a comment on the given ticket.

        Args:
            ticket_id: The tracker-native identifier for the ticket.
            body: The comment body to post.
        """
        raise NotImplementedError

    @abstractmethod
    def transition_ticket(self, ticket_id: str, target_status: str) -> None:
        """Move the ticket to a new status in its workflow.

        Args:
            ticket_id: The tracker-native identifier for the ticket.
            target_status: The workflow status to transition the ticket
                into (e.g. "In Review").
        """
        raise NotImplementedError

    @abstractmethod
    def search_tickets(self, query: str) -> list[TicketMeta]:
        """Search for tickets matching a query, for batch mode.

        Args:
            query: A tracker-native or normalized search query.

        Returns:
            A list of structured ticket data for matching tickets.
        """
        raise NotImplementedError
