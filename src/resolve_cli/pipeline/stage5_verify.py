"""Stage 5 — Verify (SPEC.md §6, Stage 5).

Goal: prove the patch works in an isolated environment.
"""

from __future__ import annotations

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.config import ResolveConfig
from resolve_cli.types import GeneratedPatch, RepoResolution, VerificationResult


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
    raise NotImplementedError
