import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from resolve_cli.llm.client import ClaudeClient


def _text_block(text: str) -> SimpleNamespace:
    return SimpleNamespace(type="text", text=text)


@patch("resolve_cli.llm.client.anthropic.Anthropic")
def test_complete_returns_concatenated_text(mock_anthropic_cls):
    mock_client = MagicMock()
    mock_anthropic_cls.return_value = mock_client
    mock_client.messages.create.return_value = SimpleNamespace(
        content=[_text_block("hello "), _text_block("world")]
    )

    client = ClaudeClient(api_key="sk-test")
    result = client.complete(system="sys", user_content="hi")

    assert result == "hello world"
    mock_client.messages.create.assert_called_once()


@patch("resolve_cli.llm.client.anthropic.Anthropic")
def test_complete_structured_parses_json(mock_anthropic_cls):
    mock_client = MagicMock()
    mock_anthropic_cls.return_value = mock_client
    payload = {"category": "config-drift", "confidence": 0.82}
    mock_client.messages.create.return_value = SimpleNamespace(
        content=[_text_block(json.dumps(payload))]
    )

    client = ClaudeClient(api_key="sk-test")
    schema = {
        "type": "object",
        "properties": {
            "category": {"type": "string"},
            "confidence": {"type": "number"},
        },
        "required": ["category", "confidence"],
        "additionalProperties": False,
    }
    result = client.complete_structured(system="sys", user_content="ticket text", schema=schema)

    assert result == payload
    _, kwargs = mock_client.messages.create.call_args
    assert kwargs["output_config"]["format"]["type"] == "json_schema"
