import json
from unittest.mock import MagicMock, patch

import pytest
from typer.testing import CliRunner

from resolve_cli.cli import app

runner = CliRunner()


@pytest.fixture
def project_dir(tmp_path, monkeypatch):
    fixtures_dir = tmp_path / "tickets"
    fixtures_dir.mkdir()
    (fixtures_dir / "PROJ-1.json").write_text(
        json.dumps(
            {
                "ticket_id": "PROJ-1",
                "tracker": "local",
                "project": "CHECKOUT",
                "component": "checkout",
                "title": "Null pointer on checkout",
                "status": "To Do",
                "description": "Crash on empty cart.\nNullPointerException: cart is null",
                "comments": [],
                "custom_fields": {},
                "attachments": [],
            }
        ),
        encoding="utf-8",
    )

    config_path = tmp_path / "resolve.config.yaml"
    config_path.write_text(
        f"""
version: 1
trackers:
  - name: local-tracker
    type: local
    mcp_server: "{fixtures_dir.as_posix()}"
    default: true
repos:
  - name: local-repo
    type: local
    mcp_server: "."
    default: true
mappings: []
policy:
  classification_threshold: 0.75
enabled_categories:
  - log-linked-null-reference
""",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    return tmp_path, config_path


@patch("resolve_cli.cli._build_code_host")
@patch("resolve_cli.pipeline.stage2_classify.ClaudeClient")
def test_issue_runs_stage0_through_stage2_then_hits_rohit_stub(
    mock_claude_cls, mock_build_code_host, project_dir
):
    _, config_path = project_dir
    mock_claude_instance = MagicMock()
    mock_claude_cls.return_value = mock_claude_instance
    mock_claude_instance.complete_structured.return_value = {
        "category": "log-linked-null-reference",
        "confidence": 0.9,
    }
    mock_build_code_host.return_value = MagicMock()

    result = runner.invoke(app, ["issue", "--ticket", "PROJ-1", "--config", str(config_path)])

    # Stage 3 (locate_code) is Rohit's stub and still raises NotImplementedError —
    # reaching it proves stage0/1/2 wiring (config load, tracker, classify) works.
    assert isinstance(result.exception, NotImplementedError)


def test_show_reports_no_runs_for_unknown_ticket(tmp_path, monkeypatch):
    monkeypatch.setattr("resolve_cli.cli.DEFAULT_DB_PATH", tmp_path / "runs.sqlite3")
    result = runner.invoke(app, ["show", "NOPE-1"])
    assert result.exit_code == 1
    assert "No runs recorded" in result.output
