import json
from unittest.mock import MagicMock, patch

from resolve_cli.eval.harness import run_harness
from resolve_cli.types import Outcome, RunRecord


def _make_record(ticket_id: str, outcome: Outcome, category=None) -> RunRecord:
    return RunRecord(
        ticket_id=ticket_id,
        tracker="local",
        repo="unresolved/unresolved",
        category=category,
        classification_confidence=0.9 if category else 0.3,
        outcome=outcome,
        files_changed=[],
        tests_run=0,
        tests_passed=0,
        new_tests_added=0,
        pr_url=None,
        duration_seconds=1.0,
        human_handoff=outcome == Outcome.HUMAN_HANDOFF,
        handoff_reason=None,
        stage_timings={},
    )


@patch("resolve_cli.eval.harness.run_pipeline")
def test_run_harness_scores_handoff_fixtures_and_flags_incomplete(mock_run_pipeline, tmp_path):
    fixtures_dir = tmp_path / "tickets"
    fixtures_dir.mkdir()
    (fixtures_dir / "H-1.json").write_text(
        json.dumps({"ticket_id": "H-1", "tracker": "local", "title": "t", "status": "To Do"}),
        encoding="utf-8",
    )
    (fixtures_dir / "A-1.json").write_text(
        json.dumps({"ticket_id": "A-1", "tracker": "local", "title": "t", "status": "To Do"}),
        encoding="utf-8",
    )
    expected_path = tmp_path / "expected.json"
    expected_path.write_text(
        json.dumps(
            {
                "H-1": {"category": None, "outcome": "HUMAN_HANDOFF"},
                "A-1": {"category": "config-drift", "outcome": "AUTONOMOUS_FIX"},
            }
        ),
        encoding="utf-8",
    )

    def fake_run_pipeline(ticket_id, config, tracker, code_host):
        if ticket_id == "H-1":
            return _make_record("H-1", Outcome.HUMAN_HANDOFF)
        raise NotImplementedError  # Stage 3 stub, as it currently does

    mock_run_pipeline.side_effect = fake_run_pipeline

    report = run_harness(
        fixtures_dir=fixtures_dir,
        expected_path=expected_path,
        tracker=MagicMock(),
        code_host=MagicMock(),
    )

    assert report.total == 2
    assert report.handoff_rate == 0.5
    assert report.incomplete_rate == 0.5
    assert report.resolution_rate == 0.0

    by_id = {r.ticket_id: r for r in report.results}
    assert by_id["H-1"].correct is True
    assert by_id["A-1"].incomplete is True
    assert by_id["A-1"].correct is False


@patch("resolve_cli.eval.harness.run_pipeline")
def test_run_harness_does_not_abort_on_unexpected_error(mock_run_pipeline, tmp_path):
    fixtures_dir = tmp_path / "tickets"
    fixtures_dir.mkdir()
    (fixtures_dir / "E-1.json").write_text(
        json.dumps({"ticket_id": "E-1", "tracker": "local", "title": "t", "status": "To Do"}),
        encoding="utf-8",
    )
    expected_path = tmp_path / "expected.json"
    expected_path.write_text(
        json.dumps({"E-1": {"category": None, "outcome": "HUMAN_HANDOFF"}}), encoding="utf-8"
    )
    mock_run_pipeline.side_effect = RuntimeError("boom")

    report = run_harness(
        fixtures_dir=fixtures_dir,
        expected_path=expected_path,
        tracker=MagicMock(),
        code_host=MagicMock(),
    )

    assert report.total == 1
    assert report.results[0].error == "boom"
    assert report.results[0].correct is False


def test_real_fixtures_load_and_are_internally_consistent():
    from resolve_cli.eval.harness import _EXPECTED_PATH, _TICKETS_DIR

    expected = json.loads(_EXPECTED_PATH.read_text(encoding="utf-8"))
    ticket_files = {p.stem for p in _TICKETS_DIR.glob("*.json")}

    assert set(expected.keys()) == ticket_files
    assert len(expected) >= 5
    for ticket_id, expectation in expected.items():
        assert expectation["outcome"] in {"AUTONOMOUS_FIX", "DRAFT_UNVERIFIED", "HUMAN_HANDOFF"}
