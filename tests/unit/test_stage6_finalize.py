import subprocess

import pytest

from resolve_cli.adapters.code.local import LocalCode
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.pipeline.stage6_finalize import finalize
from resolve_cli.types import GeneratedPatch, Outcome, TestResults, VerificationResult, VerificationStatus

from tests.factories import make_config, make_repo_resolution

_FIX_DIFF = (
    "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n"
    " def add(a, b):\n-    return a - b\n+    return a + b\n"
)


class FakeTracker(TrackerAdapter):
    def __init__(self):
        self.comments = []
        self.transitions = []

    def get_ticket(self, ticket_id):
        raise NotImplementedError

    def add_comment(self, ticket_id, body):
        self.comments.append((ticket_id, body))

    def transition_ticket(self, ticket_id, target_status):
        self.transitions.append((ticket_id, target_status))

    def search_tickets(self, query):
        raise NotImplementedError


@pytest.fixture
def git_repo_local_code(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "foo.py").write_text("def add(a, b):\n    return a - b\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@b.com", "-c", "user.name=a", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )
    return LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")


def _patch_and_result(status=VerificationStatus.PASS, passed=5, run=5):
    gp = GeneratedPatch(diff=_FIX_DIFF, new_tests="", rationale="Fixed sign error in add().")
    vr = VerificationResult(
        verification_status=status,
        test_results=TestResults(tests_run=run, tests_passed=passed, tests_failed=run - passed, output="ok"),
        container_log_url="file:///tmp/log",
    )
    return gp, vr


def test_autonomous_fix_opens_pr_comments_and_transitions(git_repo_local_code):
    lc = git_repo_local_code
    rr = make_repo_resolution()
    tracker = FakeTracker()
    gp, vr = _patch_and_result()

    result = finalize("PROJ-1", rr, gp, vr, Outcome.AUTONOMOUS_FIX, make_config(), tracker, lc)

    assert result.outcome == Outcome.AUTONOMOUS_FIX
    assert result.pr_url == "local://myrepo/pulls/1"
    assert result.ticket_updated is True
    assert len(tracker.comments) == 1
    assert tracker.transitions == [("PROJ-1", "In Review")]
    assert lc.opened_prs["myrepo"][0]["draft"] is True


def test_draft_unverified_does_not_transition_ticket(git_repo_local_code):
    lc = git_repo_local_code
    rr = make_repo_resolution()
    tracker = FakeTracker()
    gp, vr = _patch_and_result(status=VerificationStatus.FAIL, passed=3, run=5)

    result = finalize("PROJ-2", rr, gp, vr, Outcome.DRAFT_UNVERIFIED, make_config(), tracker, lc)

    assert result.outcome == Outcome.DRAFT_UNVERIFIED
    assert result.pr_url is not None
    assert tracker.transitions == []
    assert "inconclusive" in tracker.comments[0][1]


def test_auto_open_pr_disabled_skips_pr_but_still_comments(git_repo_local_code):
    lc = git_repo_local_code
    rr = make_repo_resolution()
    tracker = FakeTracker()
    gp, vr = _patch_and_result()
    config = make_config(auto_open_pr=False)

    result = finalize("PROJ-3", rr, gp, vr, Outcome.AUTONOMOUS_FIX, config, tracker, lc)

    assert result.pr_url is None
    assert len(tracker.comments) == 1
    assert "disabled by policy" in tracker.comments[0][1]


def test_auto_transition_disabled_does_not_transition(git_repo_local_code):
    lc = git_repo_local_code
    rr = make_repo_resolution()
    tracker = FakeTracker()
    gp, vr = _patch_and_result()
    config = make_config(auto_transition_ticket=False)

    finalize("PROJ-4", rr, gp, vr, Outcome.AUTONOMOUS_FIX, config, tracker, lc)

    assert tracker.transitions == []


def test_branch_name_is_sanitized():
    from resolve_cli.pipeline.stage6_finalize import _branch_name

    assert _branch_name("PROJ-4022") == "resolve/proj-4022"
    assert _branch_name("weird ticket/id!") == "resolve/weird-ticket-id"
