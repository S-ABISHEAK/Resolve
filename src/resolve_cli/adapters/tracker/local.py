"""LocalTracker — filesystem-fixture-backed TrackerAdapter.

Reads and writes ticket fixtures as JSON files on disk, one file per
ticket. This unblocks pipeline development and testing without a real
MCP connection (SPEC.md §14, step 1).

Fixture file shape (``<fixtures_dir>/<ticket_id>.json``)::

    {
      "ticket_id": "PROJ-4022",
      "tracker": "local",
      "project": "CHECKOUT",
      "component": "checkout",
      "title": "Null pointer on checkout when cart is empty",
      "status": "To Do",
      "description": "Free-form report text, may include stack traces.",
      "comments": ["comment 1", "comment 2"],
      "custom_fields": {"affected_service": "checkout-service"},
      "attachments": [
        {"filename": "trace.log", "content_type": "text/plain", "url": null}
      ]
    }
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Union

from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.types import Attachment, TicketMeta


class LocalTracker(TrackerAdapter):
    """TrackerAdapter backed by a directory of JSON ticket fixtures."""

    def __init__(self, fixtures_dir: Union[str, Path]):
        self.fixtures_dir = Path(fixtures_dir)
        if not self.fixtures_dir.is_dir():
            raise NotADirectoryError(
                f"LocalTracker fixtures_dir does not exist: {self.fixtures_dir}"
            )

    def _fixture_path(self, ticket_id: str) -> Path:
        return self.fixtures_dir / f"{ticket_id}.json"

    def _load_raw(self, ticket_id: str) -> dict:
        path = self._fixture_path(ticket_id)
        if not path.exists():
            raise FileNotFoundError(f"No ticket fixture found for {ticket_id!r} at {path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _save_raw(self, ticket_id: str, raw: dict) -> None:
        path = self._fixture_path(ticket_id)
        path.write_text(json.dumps(raw, indent=2), encoding="utf-8")

    @staticmethod
    def _to_ticket_meta(raw: dict) -> TicketMeta:
        return TicketMeta(
            ticket_id=raw["ticket_id"],
            tracker=raw.get("tracker", "local"),
            project=raw.get("project"),
            component=raw.get("component"),
            title=raw.get("title", ""),
            status=raw.get("status", ""),
            custom_fields=raw.get("custom_fields", {}),
            description=raw.get("description", ""),
            comments=list(raw.get("comments", [])),
        )

    def get_attachments(self, ticket_id: str) -> list[Attachment]:
        """Return the ticket's attachments (not part of the base contract).

        ``TrackerAdapter.get_ticket`` returns ``TicketMeta``, which does
        not carry attachments. Stage 1 (fetch) calls this directly on
        ``LocalTracker`` when it needs attachment content; a real
        MCP-backed adapter should expose an equivalent accessor.
        """
        raw = self._load_raw(ticket_id)
        return [
            Attachment(
                filename=a["filename"],
                content_type=a.get("content_type", "application/octet-stream"),
                url=a.get("url"),
                data=None,
            )
            for a in raw.get("attachments", [])
        ]

    def get_ticket(self, ticket_id: str) -> TicketMeta:
        raw = self._load_raw(ticket_id)
        return self._to_ticket_meta(raw)

    def add_comment(self, ticket_id: str, body: str) -> None:
        raw = self._load_raw(ticket_id)
        raw.setdefault("comments", []).append(body)
        self._save_raw(ticket_id, raw)

    def transition_ticket(self, ticket_id: str, target_status: str) -> None:
        raw = self._load_raw(ticket_id)
        raw["status"] = target_status
        self._save_raw(ticket_id, raw)

    def search_tickets(self, query: str) -> list[TicketMeta]:
        query_lower = query.lower()
        results: list[TicketMeta] = []
        for fixture_path in sorted(self.fixtures_dir.glob("*.json")):
            raw = json.loads(fixture_path.read_text(encoding="utf-8"))
            haystack = " ".join(
                str(raw.get(field, ""))
                for field in ("title", "description", "project", "component")
            ).lower()
            if query_lower in haystack:
                results.append(self._to_ticket_meta(raw))
        return results
