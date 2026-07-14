import json

import pytest

from resolve_cli.adapters.tracker.local import LocalTracker


@pytest.fixture
def fixtures_dir(tmp_path):
    (tmp_path / "PROJ-4022.json").write_text(
        json.dumps(
            {
                "ticket_id": "PROJ-4022",
                "tracker": "local",
                "project": "CHECKOUT",
                "component": "checkout",
                "title": "Null pointer on checkout when cart is empty",
                "status": "To Do",
                "description": "Customer reports a crash. Stack trace attached.",
                "comments": ["Initial triage comment"],
                "custom_fields": {"affected_service": "checkout-service"},
                "attachments": [
                    {"filename": "trace.log", "content_type": "text/plain", "url": None}
                ],
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_get_ticket_returns_structured_metadata(fixtures_dir):
    tracker = LocalTracker(fixtures_dir)
    ticket = tracker.get_ticket("PROJ-4022")

    assert ticket.ticket_id == "PROJ-4022"
    assert ticket.project == "CHECKOUT"
    assert ticket.component == "checkout"
    assert ticket.title == "Null pointer on checkout when cart is empty"
    assert ticket.status == "To Do"
    assert ticket.description.startswith("Customer reports")
    assert ticket.comments == ["Initial triage comment"]
    assert ticket.custom_fields == {"affected_service": "checkout-service"}


def test_get_ticket_missing_raises(fixtures_dir):
    tracker = LocalTracker(fixtures_dir)
    with pytest.raises(FileNotFoundError):
        tracker.get_ticket("DOES-NOT-EXIST")


def test_get_attachments(fixtures_dir):
    tracker = LocalTracker(fixtures_dir)
    attachments = tracker.get_attachments("PROJ-4022")
    assert len(attachments) == 1
    assert attachments[0].filename == "trace.log"


def test_add_comment_persists(fixtures_dir):
    tracker = LocalTracker(fixtures_dir)
    tracker.add_comment("PROJ-4022", "PR opened: link")

    ticket = tracker.get_ticket("PROJ-4022")
    assert ticket.comments == ["Initial triage comment", "PR opened: link"]


def test_transition_ticket_persists(fixtures_dir):
    tracker = LocalTracker(fixtures_dir)
    tracker.transition_ticket("PROJ-4022", "In Review")

    ticket = tracker.get_ticket("PROJ-4022")
    assert ticket.status == "In Review"


def test_search_tickets_matches_title_and_project(fixtures_dir):
    tracker = LocalTracker(fixtures_dir)

    assert [t.ticket_id for t in tracker.search_tickets("null pointer")] == ["PROJ-4022"]
    assert [t.ticket_id for t in tracker.search_tickets("CHECKOUT")] == ["PROJ-4022"]
    assert tracker.search_tickets("nonexistent-query") == []
