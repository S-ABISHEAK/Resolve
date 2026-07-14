"""Stage 5 — Verify (SPEC.md §6, Stage 5).

Goal: prove the patch works in an isolated environment.

Design note on ``GeneratedPatch`` shape: both ``diff`` (the code fix)
and ``new_tests`` (the regression test) are unified diff text, applied
in sequence to a fresh checkout. This keeps application uniform and
lets this stage identify which file(s) the new test landed in by
reading the diff's ``+++`` headers.
"""

from __future__ import annotations

import re
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import (
    GeneratedPatch,
    RepoResolution,
    TestResults,
    VerificationResult,
    VerificationStatus,
)
from resolve_cli.verify.docker_runner import (
    DockerUnavailableError,
    parse_test_output,
    run_in_container,
    write_container_log,
)
from resolve_cli.verify.language_detect import detect_language

_DEFAULT_REF = "HEAD"
_STATE_DIR = Path(".resolve") / "verify"
_ADDED_FILE_RE = re.compile(r"^\+\+\+ b/(.+)$", re.MULTILINE)


def verify_patch(
    generated_patch: GeneratedPatch,
    repo_resolution: RepoResolution,
    config: ResolveConfig,
    code_host: CodeHostAdapter,
) -> VerificationResult:
    """Verify a generated patch in an isolated Docker container.

    Args:
        generated_patch: The output of Stage 4.
        repo_resolution: The output of Stage 0.
        config: The loaded Resolve configuration (provides
            ``policy.max_retry_on_verify_fail``).
        code_host: The code hosting adapter for the resolved repo.

    Returns:
        The verification status (PASS/FAIL), test results, and a
        container log URL for the run.
    """
    run_id = uuid.uuid4().hex[:8]
    repo_path = Path(code_host.clone_or_fetch_repo(repo_resolution.repo_ref, _DEFAULT_REF))

    apply_error = _apply_diff(repo_path, generated_patch.diff)
    if apply_error is None:
        apply_error = _apply_diff(repo_path, generated_patch.new_tests)
    if apply_error is not None:
        return _fail(
            f"Failed to apply generated patch:\n{apply_error}",
            run_id,
            repo_path,
        )

    profile = detect_language(repo_path)
    if profile is None:
        return _fail(
            "Could not detect a supported build/test toolchain (Python or Node) in the repo.",
            run_id,
            repo_path,
        )

    try:
        # SPEC §12 defaults verification containers to no network egress.
        # MVP fixtures are not vendored, so dependency installation needs
        # registry access; we opt back in here rather than silently
        # failing every run. A pre-baked verification image with common
        # toolchains cached would let this default flip back to True.
        full_suite = run_in_container(repo_path, profile, network_disabled=False)
    except DockerUnavailableError as exc:
        return _fail(str(exc), run_id, repo_path)

    full_results = parse_test_output(profile, full_suite.output)
    if full_suite.exit_code != 0 or full_suite.timed_out or full_results.tests_failed > 0:
        return _finish(
            VerificationStatus.FAIL, full_results, run_id, repo_path, full_suite.output
        )

    new_test_files = _ADDED_FILE_RE.findall(generated_patch.new_tests)
    if new_test_files:
        test_command = _test_command_for(profile, new_test_files)
        try:
            new_test_run = run_in_container(
                repo_path, profile, command=test_command, network_disabled=False
            )
        except DockerUnavailableError as exc:
            return _fail(str(exc), run_id, repo_path)

        new_test_results = parse_test_output(profile, new_test_run.output)
        if new_test_run.exit_code != 0 or new_test_run.timed_out or new_test_results.tests_failed > 0:
            return _finish(
                VerificationStatus.FAIL,
                new_test_results,
                run_id,
                repo_path,
                new_test_run.output,
            )

    return _finish(VerificationStatus.PASS, full_results, run_id, repo_path, full_suite.output)


def _test_command_for(profile, test_files: list[str]) -> list[str]:
    if profile.language == "python":
        return ["pytest", "-q", *test_files]
    if profile.language == "node":
        return ["npx", "--yes", "jest", "--ci", *test_files]
    return profile.test_command


def _apply_diff(repo_path: Path, diff_text: str) -> Optional[str]:
    """Apply unified diff text to the repo. Returns an error string, or None on success."""
    if not diff_text.strip():
        return None

    is_git_repo = (repo_path / ".git").exists()
    if is_git_repo:
        result = subprocess.run(
            ["git", "apply", "--whitespace=fix", "-"],
            cwd=repo_path,
            input=diff_text,
            capture_output=True,
            text=True,
        )
        if result.returncode == 0:
            return None

    result = subprocess.run(
        ["patch", "-p1", "--forward", "--batch"],
        cwd=repo_path,
        input=diff_text,
        capture_output=True,
        text=True,
    )
    if result.returncode == 0:
        return None
    return result.stdout + result.stderr


def _fail(message: str, run_id: str, repo_path: Path) -> VerificationResult:
    results = TestResults(tests_run=0, tests_passed=0, tests_failed=0, output=message)
    return _finish(VerificationStatus.FAIL, results, run_id, repo_path, message)


def _finish(
    status: VerificationStatus,
    results: TestResults,
    run_id: str,
    repo_path: Path,
    raw_output: str,
) -> VerificationResult:
    log_url = write_container_log(_STATE_DIR, run_id, raw_output)
    return VerificationResult(
        verification_status=status,
        test_results=results,
        container_log_url=log_url,
    )
