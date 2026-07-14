"""Integration test chaining Stages 3-6 (Person B's stages) end to end.

Stages 0-2 are Person A's and aren't implemented yet, so this test
starts from a hand-built RepoResolution/TicketData/Classification --
exactly what stage3_locate would receive from a real Stage 0-2 run --
and drives locate -> generate -> verify -> finalize against a real
LocalCode fixture repo, with only the LLM call and the Docker
container run mocked out.
"""

import subprocess

from resolve_cli.adapters.code.local import LocalCode
from resolve_cli.adapters.tracker.base import TrackerAdapter
from resolve_cli.pipeline.stage3_locate import locate_code
from resolve_cli.pipeline.stage4_generate import generate_patch
from resolve_cli.pipeline.stage5_verify import verify_patch
from resolve_cli.pipeline.stage6_finalize import finalize
from resolve_cli.types import Outcome, VerificationStatus
from resolve_cli.verify.docker_runner import ContainerRunResult

from tests.factories import make_classification, make_config, make_repo_resolution, make_ticket_data

_FIX_DIFF = (
    "--- a/cart.py\n+++ b/cart.py\n@@ -1,5 +1,5 @@\n"
    " class CartValidator:\n"
    "     def validate(self, cart):\n"
    "         if cart is None:\n"
    "-            raise CartEmptyError(cart.items)\n"
    "+            raise CartEmptyError(\"cart is empty\")\n"
    "         return True\n"
)
_NEW_TEST_DIFF = (
    "--- a/test_cart.py\n+++ b/test_cart.py\n@@ -1,2 +1,6 @@\n"
    " from cart import CartValidator\n"
    " \n"
    "+def test_validate_raises_on_empty_cart():\n"
    "+    import pytest\n"
    "+    with pytest.raises(Exception):\n"
    "+        CartValidator().validate(None)\n"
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


def _build_repo(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1"\n')
    (repo / "cart.py").write_text(
        "class CartValidator:\n"
        "    def validate(self, cart):\n"
        "        if cart is None:\n"
        "            raise CartEmptyError(cart.items)\n"
        "        return True\n"
    )
    (repo / "test_cart.py").write_text(
        "from cart import CartValidator\n\n"
    )
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@b.com", "-c", "user.name=a", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )
    return repo


def test_full_pipeline_stage3_to_stage6_autonomous_fix(tmp_path, monkeypatch):
    _build_repo(tmp_path)
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    tracker = FakeTracker()
    rr = make_repo_resolution()
    config = make_config()

    ticket_data = make_ticket_data(
        ticket_id="PROJ-4022",
        title="Null pointer on checkout when cart is empty",
        human_context="Customers see a crash when checking out with an empty cart.",
        log_content="AttributeError at cart.py:4 in CartValidator.validate",
    )
    classification = make_classification()

    # Stage 3 -- real, against the LocalCode fixture.
    located_code = locate_code(ticket_data, classification, rr, config, lc)
    assert located_code.confidence >= config.policy.locate_confidence_threshold
    assert located_code.files[0].path == "cart.py"

    # Stage 4 -- LLM call mocked, everything else (prompt build, diff
    # validation) is real.
    import resolve_cli.pipeline.stage4_generate as stage4_module

    monkeypatch.setattr(
        stage4_module,
        "_call_llm",
        lambda prompt, retry_note=None: {
            "diff": _FIX_DIFF,
            "new_tests": _NEW_TEST_DIFF,
            "rationale": "Pass a clear error message instead of the raw cart.items attribute access.",
        },
    )
    generated_patch = generate_patch(ticket_data, classification, located_code, config)
    assert "cart is empty" in generated_patch.diff

    # Stage 5 -- Docker run mocked (no real daemon in this environment),
    # diff application and language detection are real.
    import resolve_cli.pipeline.stage5_verify as stage5_module

    monkeypatch.setattr(
        stage5_module,
        "run_in_container",
        lambda *a, **kw: ContainerRunResult(exit_code=0, output="2 passed in 0.02s"),
    )
    verification_result = verify_patch(generated_patch, rr, config, lc)
    assert verification_result.verification_status == VerificationStatus.PASS

    # Stage 6 -- real, against LocalCode + FakeTracker.
    finalize_result = finalize(
        "PROJ-4022", rr, generated_patch, verification_result, Outcome.AUTONOMOUS_FIX, config, tracker, lc
    )

    assert finalize_result.outcome == Outcome.AUTONOMOUS_FIX
    assert finalize_result.pr_url == "local://myrepo/pulls/1"
    assert tracker.transitions == [("PROJ-4022", "In Review")]
    assert lc.pushed_branches["myrepo"]["resolve/proj-4022"] == "Resolve: fix PROJ-4022"
