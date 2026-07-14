import subprocess
from pathlib import Path

import resolve_cli.pipeline.stage5_verify as stage5
from resolve_cli.adapters.code.local import LocalCode
from resolve_cli.types import GeneratedPatch, VerificationStatus
from resolve_cli.verify.docker_runner import ContainerRunResult

from tests.factories import make_config, make_repo_resolution

_FIX_DIFF = (
    "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n"
    " def add(a, b):\n-    return a - b\n+    return a + b\n"
)


def _make_python_git_repo(tmp_path):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.1"\n')
    (repo / "foo.py").write_text("def add(a, b):\n    return a - b\n")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@b.com", "-c", "user.name=a", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )
    return repo


def test_apply_diff_succeeds_on_git_repo(tmp_path):
    repo = _make_python_git_repo(tmp_path)

    error = stage5._apply_diff(repo, _FIX_DIFF)

    assert error is None
    assert "return a + b" in (repo / "foo.py").read_text()


def test_apply_diff_empty_string_is_noop(tmp_path):
    repo = _make_python_git_repo(tmp_path)

    error = stage5._apply_diff(repo, "")

    assert error is None
    assert "return a - b" in (repo / "foo.py").read_text()


def test_apply_diff_failure_returns_error_message(tmp_path):
    repo = _make_python_git_repo(tmp_path)
    bad_diff = "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n garbage that will not apply\n"

    error = stage5._apply_diff(repo, bad_diff)

    assert error is not None


def test_verify_patch_pass_when_full_suite_and_new_test_pass(tmp_path, monkeypatch):
    repo = _make_python_git_repo(tmp_path)
    (repo / "test_foo.py").write_text("from foo import add\ndef test_add():\n    assert add(1, 2) == 3\n")

    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()
    gp = GeneratedPatch(diff=_FIX_DIFF, new_tests="", rationale="fix add")

    monkeypatch.setattr(
        stage5,
        "run_in_container",
        lambda *a, **kw: ContainerRunResult(exit_code=0, output="1 passed in 0.01s"),
    )

    result = stage5.verify_patch(gp, rr, make_config(), lc)

    assert result.verification_status == VerificationStatus.PASS
    assert result.test_results.tests_passed == 1
    assert result.container_log_url is not None


def test_verify_patch_fails_when_full_suite_fails(tmp_path, monkeypatch):
    repo = _make_python_git_repo(tmp_path)
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()
    gp = GeneratedPatch(diff=_FIX_DIFF, new_tests="", rationale="fix add")

    monkeypatch.setattr(
        stage5,
        "run_in_container",
        lambda *a, **kw: ContainerRunResult(exit_code=1, output="1 failed, 0 passed in 0.01s"),
    )

    result = stage5.verify_patch(gp, rr, make_config(), lc)

    assert result.verification_status == VerificationStatus.FAIL


def test_verify_patch_fails_when_diff_does_not_apply(tmp_path, monkeypatch):
    repo = _make_python_git_repo(tmp_path)
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()
    bad_diff = "--- a/foo.py\n+++ b/foo.py\n@@ -1,2 +1,2 @@\n garbage\n"
    gp = GeneratedPatch(diff=bad_diff, new_tests="", rationale="broken patch")

    result = stage5.verify_patch(gp, rr, make_config(), lc)

    assert result.verification_status == VerificationStatus.FAIL
    assert result.test_results.tests_run == 0


def test_verify_patch_fails_when_no_supported_toolchain(tmp_path, monkeypatch):
    repo = tmp_path / "myrepo"
    repo.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    (repo / "README.md").write_text("nothing to detect")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)
    subprocess.run(
        ["git", "-c", "user.email=a@b.com", "-c", "user.name=a", "commit", "-q", "-m", "init"],
        cwd=repo,
        check=True,
    )
    lc = LocalCode(root_dir=tmp_path, work_dir=tmp_path / "work")
    rr = make_repo_resolution()
    gp = GeneratedPatch(diff="", new_tests="", rationale="no-op")

    result = stage5.verify_patch(gp, rr, make_config(), lc)

    assert result.verification_status == VerificationStatus.FAIL
    assert "toolchain" in result.test_results.output
