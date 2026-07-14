"""Shared typed data structures for the Resolve pipeline.

This module is the frozen contract between all pipeline stages and
adapters. Stage input/output shapes come from SPEC.md §6; the run
record shape comes from SPEC.md §7.4.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional


class Outcome(str, Enum):
    """Tri-state outcome contract (SPEC §3)."""

    AUTONOMOUS_FIX = "AUTONOMOUS_FIX"
    DRAFT_UNVERIFIED = "DRAFT_UNVERIFIED"
    HUMAN_HANDOFF = "HUMAN_HANDOFF"


class TicketCategory(str, Enum):
    """Supported ticket categories (SPEC §4)."""

    DEPENDENCY_BUMP = "dependency-bump"
    CONFIG_DRIFT = "config-drift"
    FLAKY_TEST = "flaky-test"
    LOG_LINKED_NULL_REFERENCE = "log-linked-null-reference"


class VerificationStatus(str, Enum):
    """Result of Stage 5 verification (SPEC §6, Stage 5)."""

    PASS = "PASS"
    FAIL = "FAIL"


# ---------------------------------------------------------------------------
# Stage 0 — Repo resolution
# ---------------------------------------------------------------------------


@dataclass
class RepoRef:
    """A reference to a specific code repository on a specific host."""

    host: str
    slug: str


@dataclass
class RepoResolution:
    """Output of Stage 0 (SPEC §6, Stage 0)."""

    repo_ref: RepoRef
    confidence: float
    resolution_method: str


# ---------------------------------------------------------------------------
# Stage 1 — Fetch
# ---------------------------------------------------------------------------


@dataclass
class Attachment:
    """A single ticket attachment."""

    filename: str
    content_type: str
    url: Optional[str] = None
    data: Optional[bytes] = None


@dataclass
class TicketMeta:
    """Structured ticket metadata as returned by a TrackerAdapter."""

    ticket_id: str
    tracker: str
    project: Optional[str]
    component: Optional[str]
    title: str
    status: str
    custom_fields: dict[str, Any] = field(default_factory=dict)
    description: str = ""
    comments: list[str] = field(default_factory=list)


@dataclass
class TicketData:
    """Output of Stage 1 (SPEC §6, Stage 1)."""

    ticket_meta: TicketMeta
    human_context: str
    log_content: str
    attachments: list[Attachment] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Stage 2 — Classify
# ---------------------------------------------------------------------------


@dataclass
class Classification:
    """Output of Stage 2 (SPEC §6, Stage 2)."""

    category: Optional[TicketCategory]
    confidence: float


# ---------------------------------------------------------------------------
# Stage 3 — Locate
# ---------------------------------------------------------------------------


@dataclass
class LineRange:
    start: int
    end: int


@dataclass
class CodeLocation:
    """A single candidate code location with supporting evidence."""

    path: str
    line_range: LineRange
    evidence: str


@dataclass
class LocatedCode:
    """Output of Stage 3 (SPEC §6, Stage 3)."""

    files: list[CodeLocation]
    confidence: float


# ---------------------------------------------------------------------------
# Stage 4 — Generate
# ---------------------------------------------------------------------------


@dataclass
class GeneratedPatch:
    """Output of Stage 4 (SPEC §6, Stage 4)."""

    diff: str
    new_tests: str
    rationale: str


# ---------------------------------------------------------------------------
# Stage 5 — Verify
# ---------------------------------------------------------------------------


@dataclass
class TestResults:
    """Summary of a test suite run inside the verification container."""

    tests_run: int
    tests_passed: int
    tests_failed: int
    output: str = ""


@dataclass
class VerificationResult:
    """Output of Stage 5 (SPEC §6, Stage 5)."""

    verification_status: VerificationStatus
    test_results: TestResults
    container_log_url: Optional[str]


# ---------------------------------------------------------------------------
# Stage 6 — Finalize
# ---------------------------------------------------------------------------


@dataclass
class FinalizeResult:
    """Output of Stage 6 (SPEC §6, Stage 6)."""

    outcome: Outcome
    pr_url: Optional[str]
    ticket_updated: bool


# ---------------------------------------------------------------------------
# Run record (SPEC §7.4) — machine-readable, persisted per run
# ---------------------------------------------------------------------------


@dataclass
class RunRecord:
    """Machine-readable record of a single end-to-end pipeline run."""

    ticket_id: str
    tracker: str
    repo: str
    category: Optional[str]
    classification_confidence: Optional[float]
    outcome: Outcome
    files_changed: list[str]
    tests_run: int
    tests_passed: int
    new_tests_added: int
    pr_url: Optional[str]
    duration_seconds: float
    human_handoff: bool
    handoff_reason: Optional[str]
    stage_timings: dict[str, float] = field(default_factory=dict)
