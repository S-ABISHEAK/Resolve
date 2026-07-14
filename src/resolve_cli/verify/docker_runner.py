"""Sandboxed test execution via Docker (SPEC.md §6 Stage 5, §12).

Runs a repo's install + test commands inside an isolated container and
parses the test framework's summary output into a ``TestResults``. No
network egress by default (SPEC §12) — installs that require network
access (most real-world dependency installs) must opt in explicitly via
``network_disabled=False``, since a from-scratch clean-room install and
"no network egress" are in tension and the caller must make that
tradeoff knowingly rather than have it silently decided here.

The ``docker`` package is an optional dependency (``resolve-cli[docker]``)
so importing this module without it installed only fails when a
container is actually run, not at import time.
"""

from __future__ import annotations

import re
import shlex
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union

from resolve_cli.types import TestResults
from resolve_cli.verify.language_detect import LanguageProfile

DEFAULT_TIMEOUT_SECONDS = 300
DEFAULT_MEM_LIMIT = "2g"


class DockerUnavailableError(RuntimeError):
    """Raised when the `docker` package or daemon is not available."""


@dataclass
class ContainerRunResult:
    """Raw result of running a command in the verification container."""

    exit_code: int
    output: str
    timed_out: bool = False


def run_in_container(
    repo_path: Union[str, Path],
    profile: LanguageProfile,
    command: Optional[list[str]] = None,
    network_disabled: bool = True,
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS,
) -> ContainerRunResult:
    """Run install + test (or a custom command) inside an isolated container.

    Args:
        repo_path: Local path to the checked-out (and patched) repo.
        profile: The detected language/tooling profile.
        command: Override for the test command; defaults to
            ``profile.test_command``. Used to run a single test in
            isolation (e.g. just the new regression test).
        network_disabled: Whether to disable network egress for the
            container (SPEC §12 default). Set to ``False`` if the
            install step needs to reach a package registry.
        timeout_seconds: Wall-clock timeout for the whole
            install-and-test run.

    Returns:
        The container's combined stdout/stderr and exit code.

    Raises:
        DockerUnavailableError: If the `docker` package isn't
            installed or the Docker daemon isn't reachable.
    """
    try:
        import docker
        from docker.errors import DockerException
    except ImportError as exc:
        raise DockerUnavailableError(
            "The 'docker' package is required to run verification. "
            "Install it with: pip install 'resolve-cli[docker]'"
        ) from exc

    test_command = command if command is not None else profile.test_command
    install_cmd = " ".join(shlex.quote(c) for c in profile.install_command)
    test_cmd = " ".join(shlex.quote(c) for c in test_command)
    shell_command = f"{install_cmd} && {test_cmd}"

    try:
        client = docker.from_env()
    except DockerException as exc:
        raise DockerUnavailableError(f"Docker daemon is not reachable: {exc}") from exc

    repo_path = str(Path(repo_path).resolve())
    container = None
    try:
        container = client.containers.run(
            profile.docker_image,
            command=["sh", "-c", shell_command],
            volumes={repo_path: {"bind": "/workspace", "mode": "rw"}},
            working_dir="/workspace",
            network_disabled=network_disabled,
            mem_limit=DEFAULT_MEM_LIMIT,
            detach=True,
        )
        try:
            wait_result = container.wait(timeout=timeout_seconds)
            exit_code = wait_result.get("StatusCode", 1)
            timed_out = False
        except Exception:
            container.stop(timeout=5)
            exit_code = 1
            timed_out = True
        output = container.logs(stdout=True, stderr=True).decode("utf-8", errors="replace")
    finally:
        if container is not None:
            container.remove(force=True)
        client.close()

    return ContainerRunResult(exit_code=exit_code, output=output, timed_out=timed_out)


def parse_test_output(profile: LanguageProfile, output: str) -> TestResults:
    """Parse a test framework's summary line into structured results."""
    if profile.language == "python":
        return _parse_pytest_output(output)
    if profile.language == "node":
        return _parse_node_output(output)
    return TestResults(tests_run=0, tests_passed=0, tests_failed=0, output=output)


def _parse_pytest_output(output: str) -> TestResults:
    summary_line = ""
    for line in reversed(output.splitlines()):
        if re.search(r"\d+ (passed|failed|error)", line):
            summary_line = line
            break

    counts = {"passed": 0, "failed": 0, "error": 0}
    for key in counts:
        match = re.search(rf"(\d+) {key}", summary_line)
        if match:
            counts[key] = int(match.group(1))

    tests_failed = counts["failed"] + counts["error"]
    tests_run = counts["passed"] + tests_failed
    return TestResults(
        tests_run=tests_run,
        tests_passed=counts["passed"],
        tests_failed=tests_failed,
        output=output,
    )


def _parse_node_output(output: str) -> TestResults:
    # Jest's "Tests:" summary line, e.g. "Tests: 1 failed, 11 passed, 12 total"
    match = re.search(
        r"Tests:\s+(?:(\d+) failed, )?(?:(\d+) skipped, )?(?:(\d+) passed, )?(\d+) total",
        output,
    )
    if match:
        failed = int(match.group(1) or 0)
        passed = int(match.group(3) or 0)
        total = int(match.group(4))
        return TestResults(tests_run=total, tests_passed=passed, tests_failed=failed, output=output)
    return TestResults(tests_run=0, tests_passed=0, tests_failed=0, output=output)


def write_container_log(work_dir: Union[str, Path], run_id: str, output: str) -> str:
    """Persist container output to disk and return a ``file://`` log URL."""
    log_dir = Path(work_dir) / "container_logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"{run_id}-{int(time.time())}.log"
    log_path.write_text(output, encoding="utf-8")
    return f"file://{log_path.resolve()}"
