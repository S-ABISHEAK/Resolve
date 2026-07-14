"""Evaluation harness (SPEC.md §11).

Runs the pipeline against a fixed benchmark of ticket fixtures and
reports resolution/partial/handoff/false-fix rates and time-to-PR.

Current limitation: Stage 3 (locate) through Stage 6 (finalize) are
Rohit's stubs and still raise ``NotImplementedError``. Fixtures whose
expected outcome is ``AUTONOMOUS_FIX``/``DRAFT_UNVERIFIED`` therefore
can't be scored end-to-end yet and are reported as "incomplete" rather
than pass/fail. Fixtures expected to ``HUMAN_HANDOFF`` (the
classification gate correctly deferring) *are* fully measurable today,
since that path never reaches Stage 3.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from unittest.mock import MagicMock

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.adapters.tracker.local import LocalTracker
from resolve_cli.config import Policy, ResolveConfig
from resolve_cli.pipeline import run_pipeline
from resolve_cli.types import TicketCategory

_FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"
_TICKETS_DIR = _FIXTURES_DIR / "tickets"
_EXPECTED_PATH = _FIXTURES_DIR / "expected.json"


@dataclass
class FixtureResult:
    ticket_id: str
    expected_outcome: str
    expected_category: Optional[str]
    actual_outcome: Optional[str]
    actual_category: Optional[str]
    incomplete: bool
    error: Optional[str]

    @property
    def correct(self) -> bool:
        if self.incomplete or self.error:
            return False
        return self.actual_outcome == self.expected_outcome


@dataclass
class HarnessReport:
    results: list[FixtureResult]

    @property
    def total(self) -> int:
        return len(self.results)

    def _rate(self, predicate) -> float:
        if not self.results:
            return 0.0
        return sum(1 for r in self.results if predicate(r)) / len(self.results)

    @property
    def resolution_rate(self) -> float:
        return self._rate(lambda r: r.expected_outcome == "AUTONOMOUS_FIX" and r.correct)

    @property
    def partial_rate(self) -> float:
        return self._rate(lambda r: r.expected_outcome == "DRAFT_UNVERIFIED" and r.correct)

    @property
    def handoff_rate(self) -> float:
        return self._rate(lambda r: r.expected_outcome == "HUMAN_HANDOFF" and r.correct)

    @property
    def incomplete_rate(self) -> float:
        return self._rate(lambda r: r.incomplete)

    def to_markdown(self) -> str:
        lines = [
            "| Metric | Value |",
            "|---|---|",
            f"| Resolution rate (correct autonomous fix) | {self.resolution_rate:.0%} |",
            f"| Partial rate (draft, unverified) | {self.partial_rate:.0%} |",
            f"| Handoff rate (correctly deferred) | {self.handoff_rate:.0%} |",
            f"| False-fix rate | N/A (requires Stage 3-6) |",
            f"| Average time-to-PR | N/A (requires Stage 3-6) |",
            f"| Incomplete (blocked on Stage 3-6 stubs) | {self.incomplete_rate:.0%} |",
            f"| Fixtures evaluated | {self.total} |",
        ]
        return "\n".join(lines)


def _default_config() -> ResolveConfig:
    return ResolveConfig(
        version=1,
        enabled_categories=[c.value for c in TicketCategory],
        policy=Policy(),
    )


def run_harness(
    fixtures_dir: Path = _TICKETS_DIR,
    expected_path: Path = _EXPECTED_PATH,
    config: Optional[ResolveConfig] = None,
    tracker: Optional[TrackerAdapter] = None,
    code_host: Optional[CodeHostAdapter] = None,
) -> HarnessReport:
    """Run the pipeline against every fixture and report the results.

    Args:
        fixtures_dir: Directory of LocalTracker-format ticket fixtures.
        expected_path: Path to the JSON file mapping ticket_id to its
            expected ``{"category": ..., "outcome": ...}``.
        config: Resolve configuration to run fixtures against. Defaults
            to all four categories enabled at SPEC-default thresholds.
        tracker: Tracker adapter to use. Defaults to a LocalTracker over
            ``fixtures_dir``.
        code_host: Code host adapter to use. Defaults to a stand-in
            mock, since no code host adapter is required to exercise
            Stage 0-2.

    Returns:
        The harness report with per-fixture results and aggregate rates.
    """
    config = config or _default_config()
    tracker = tracker or LocalTracker(fixtures_dir)
    code_host = code_host or MagicMock()

    expected = json.loads(expected_path.read_text(encoding="utf-8"))
    results: list[FixtureResult] = []

    for ticket_id, expectation in expected.items():
        try:
            record = run_pipeline(ticket_id, config, tracker, code_host)
            results.append(
                FixtureResult(
                    ticket_id=ticket_id,
                    expected_outcome=expectation["outcome"],
                    expected_category=expectation.get("category"),
                    actual_outcome=record.outcome.value,
                    actual_category=record.category,
                    incomplete=False,
                    error=None,
                )
            )
        except NotImplementedError:
            results.append(
                FixtureResult(
                    ticket_id=ticket_id,
                    expected_outcome=expectation["outcome"],
                    expected_category=expectation.get("category"),
                    actual_outcome=None,
                    actual_category=None,
                    incomplete=True,
                    error=None,
                )
            )
        except Exception as exc:  # noqa: BLE001 - harness must not abort on one bad fixture
            results.append(
                FixtureResult(
                    ticket_id=ticket_id,
                    expected_outcome=expectation["outcome"],
                    expected_category=expectation.get("category"),
                    actual_outcome=None,
                    actual_category=None,
                    incomplete=False,
                    error=str(exc),
                )
            )

    return HarnessReport(results=results)


if __name__ == "__main__":
    _start = time.monotonic()
    report = run_harness()
    print(report.to_markdown())
    print(f"\nCompleted in {time.monotonic() - _start:.1f}s.")
