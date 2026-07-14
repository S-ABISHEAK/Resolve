from resolve_cli.storage.sqlite import get_latest_run, get_run_history, save_run
from resolve_cli.types import Outcome, RunRecord


def _record(ticket_id: str, outcome: Outcome = Outcome.AUTONOMOUS_FIX) -> RunRecord:
    return RunRecord(
        ticket_id=ticket_id,
        tracker="jira",
        repo="github.com/org/checkout-service",
        category="log-linked-null-reference",
        classification_confidence=0.91,
        outcome=outcome,
        files_changed=["src/checkout/CartValidator.java"],
        tests_run=12,
        tests_passed=12,
        new_tests_added=1,
        pr_url="github.com/org/checkout-service/pull/1842",
        duration_seconds=47.0,
        human_handoff=False,
        handoff_reason=None,
        stage_timings={"stage0_repo": 0.1, "stage1_fetch": 0.2},
    )


def test_save_and_get_latest_run(tmp_path):
    db_path = tmp_path / "runs.sqlite3"
    save_run(db_path, _record("PROJ-4022"))

    result = get_latest_run(db_path, "PROJ-4022")

    assert result is not None
    assert result.ticket_id == "PROJ-4022"
    assert result.outcome == Outcome.AUTONOMOUS_FIX
    assert result.files_changed == ["src/checkout/CartValidator.java"]
    assert result.stage_timings == {"stage0_repo": 0.1, "stage1_fetch": 0.2}


def test_get_latest_run_returns_none_when_missing(tmp_path):
    db_path = tmp_path / "runs.sqlite3"
    assert get_latest_run(db_path, "NOPE-1") is None


def test_get_run_history_returns_newest_first(tmp_path):
    db_path = tmp_path / "runs.sqlite3"
    save_run(db_path, _record("PROJ-1", Outcome.HUMAN_HANDOFF))
    save_run(db_path, _record("PROJ-1", Outcome.AUTONOMOUS_FIX))

    history = get_run_history(db_path, "PROJ-1")

    assert len(history) == 2
    assert history[0].outcome == Outcome.AUTONOMOUS_FIX
    assert history[1].outcome == Outcome.HUMAN_HANDOFF
