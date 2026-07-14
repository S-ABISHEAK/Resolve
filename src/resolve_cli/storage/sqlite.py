"""SQLite persistence for run records (SPEC.md §7.4).

Powers `resolve show <ticket>` and the local run history.
"""

from __future__ import annotations

import json
import sqlite3
import time
from pathlib import Path
from typing import Optional, Union

from resolve_cli.types import Outcome, RunRecord

_SCHEMA = """
CREATE TABLE IF NOT EXISTS run_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticket_id TEXT NOT NULL,
    tracker TEXT NOT NULL,
    repo TEXT NOT NULL,
    category TEXT,
    classification_confidence REAL,
    outcome TEXT NOT NULL,
    files_changed TEXT NOT NULL,
    tests_run INTEGER NOT NULL,
    tests_passed INTEGER NOT NULL,
    new_tests_added INTEGER NOT NULL,
    pr_url TEXT,
    duration_seconds REAL NOT NULL,
    human_handoff INTEGER NOT NULL,
    handoff_reason TEXT,
    stage_timings TEXT NOT NULL,
    recorded_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_run_records_ticket_id ON run_records (ticket_id);
"""


def init_db(path: Union[str, Path]) -> None:
    """Create the run_records table if it doesn't already exist.

    Args:
        path: Path to the SQLite database file. Parent directories are
            created if missing.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as conn:
        conn.executescript(_SCHEMA)


def save_run(path: Union[str, Path], record: RunRecord) -> None:
    """Persist a run record.

    Args:
        path: Path to the SQLite database file.
        record: The run record to persist.
    """
    init_db(path)
    with sqlite3.connect(path) as conn:
        conn.execute(
            """
            INSERT INTO run_records (
                ticket_id, tracker, repo, category, classification_confidence,
                outcome, files_changed, tests_run, tests_passed, new_tests_added,
                pr_url, duration_seconds, human_handoff, handoff_reason,
                stage_timings, recorded_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.ticket_id,
                record.tracker,
                record.repo,
                record.category,
                record.classification_confidence,
                record.outcome.value,
                json.dumps(record.files_changed),
                record.tests_run,
                record.tests_passed,
                record.new_tests_added,
                record.pr_url,
                record.duration_seconds,
                int(record.human_handoff),
                record.handoff_reason,
                json.dumps(record.stage_timings),
                time.time(),
            ),
        )


def _row_to_record(row: sqlite3.Row) -> RunRecord:
    return RunRecord(
        ticket_id=row["ticket_id"],
        tracker=row["tracker"],
        repo=row["repo"],
        category=row["category"],
        classification_confidence=row["classification_confidence"],
        outcome=Outcome(row["outcome"]),
        files_changed=json.loads(row["files_changed"]),
        tests_run=row["tests_run"],
        tests_passed=row["tests_passed"],
        new_tests_added=row["new_tests_added"],
        pr_url=row["pr_url"],
        duration_seconds=row["duration_seconds"],
        human_handoff=bool(row["human_handoff"]),
        handoff_reason=row["handoff_reason"],
        stage_timings=json.loads(row["stage_timings"]),
    )


def get_latest_run(path: Union[str, Path], ticket_id: str) -> Optional[RunRecord]:
    """Return the most recent run record for a ticket, if any.

    Args:
        path: Path to the SQLite database file.
        ticket_id: The tracker-native ticket identifier.

    Returns:
        The most recently recorded run for the ticket, or ``None`` if
        the ticket has never been run.
    """
    init_db(path)
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        row = conn.execute(
            "SELECT * FROM run_records WHERE ticket_id = ? ORDER BY recorded_at DESC LIMIT 1",
            (ticket_id,),
        ).fetchone()
    return _row_to_record(row) if row else None


def get_run_history(path: Union[str, Path], ticket_id: str) -> list[RunRecord]:
    """Return all run records for a ticket, newest first.

    Args:
        path: Path to the SQLite database file.
        ticket_id: The tracker-native ticket identifier.

    Returns:
        All recorded runs for the ticket, ordered newest first.
    """
    init_db(path)
    with sqlite3.connect(path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT * FROM run_records WHERE ticket_id = ? ORDER BY recorded_at DESC",
            (ticket_id,),
        ).fetchall()
    return [_row_to_record(row) for row in rows]
