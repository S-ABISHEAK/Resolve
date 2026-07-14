from unittest.mock import MagicMock, patch

from resolve_cli.config import ResolveConfig
from resolve_cli.pipeline.stage2_classify import classify_ticket
from resolve_cli.types import TicketCategory, TicketData, TicketMeta


def _ticket_data() -> TicketData:
    return TicketData(
        ticket_meta=TicketMeta(
            ticket_id="PROJ-1",
            tracker="local",
            project="CHECKOUT",
            component="checkout",
            title="Null pointer on checkout when cart is empty",
            status="To Do",
        ),
        human_context="Customers report a crash when the cart is empty.",
        log_content="NullPointerException: cart is null\n  at CartValidator.java:142",
    )


def _config() -> ResolveConfig:
    return ResolveConfig(version=1, enabled_categories=["log-linked-null-reference", "config-drift"])


@patch("resolve_cli.pipeline.stage2_classify.ClaudeClient")
def test_classify_ticket_returns_matched_category(mock_claude_cls):
    mock_instance = MagicMock()
    mock_claude_cls.return_value = mock_instance
    mock_instance.complete_structured.return_value = {
        "category": "log-linked-null-reference",
        "confidence": 0.91,
    }

    result = classify_ticket(_ticket_data(), _config())

    assert result.category == TicketCategory.LOG_LINKED_NULL_REFERENCE
    assert result.confidence == 0.91

    _, kwargs = mock_instance.complete_structured.call_args
    assert kwargs["schema"]["properties"]["category"]["enum"] == [
        "log-linked-null-reference",
        "config-drift",
        "none",
    ]


@patch("resolve_cli.pipeline.stage2_classify.ClaudeClient")
def test_classify_ticket_handles_none_sentinel(mock_claude_cls):
    mock_instance = MagicMock()
    mock_claude_cls.return_value = mock_instance
    mock_instance.complete_structured.return_value = {"category": "none", "confidence": 0.4}

    result = classify_ticket(_ticket_data(), _config())

    assert result.category is None
    assert result.confidence == 0.4
