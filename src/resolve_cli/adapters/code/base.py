"""CodeHostAdapter interface — the contract for code hosting adapters.

Every code hosting adapter (GitHub, GitLab, Bitbucket, local filesystem)
must implement this interface via calls to its underlying MCP server
(or, for the local adapter, direct filesystem access). See SPEC.md §5.3.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Optional

from resolve_cli.types import RepoRef


class CodeHostAdapter(ABC):
    """Abstract base class for code hosting adapters."""

    @abstractmethod
    def clone_or_fetch_repo(self, repo_ref: RepoRef, ref: str) -> str:
        """Make the repo contents available locally.

        Args:
            repo_ref: The repository to clone or fetch.
            ref: The branch, tag, or commit to check out.

        Returns:
            The local filesystem path where the repo is available.
        """
        raise NotImplementedError

    @abstractmethod
    def commit_and_push(
        self,
        repo_ref: RepoRef,
        branch: str,
        base_ref: str,
        diff: str,
        commit_message: str,
    ) -> None:
        """Create/update `branch` from `base_ref` with `diff` applied, and push it.

        Added alongside `open_pull_request` (SPEC §5.3): that method
        takes no content, so without this there is no ABC-sanctioned
        way to actually land a generated patch on the code host before
        opening a PR against it.

        Args:
            repo_ref: The repository to write to.
            branch: The branch to create or update.
            base_ref: The branch, tag, or commit `branch` is created from.
            diff: Unified diff text to apply on top of `base_ref`.
            commit_message: The commit message for the resulting commit.
        """
        raise NotImplementedError

    @abstractmethod
    def get_file(self, repo_ref: RepoRef, path: str, ref: str) -> str:
        """Read a specific file from the repo at a given ref.

        Args:
            repo_ref: The repository to read from.
            path: The file path within the repo.
            ref: The branch, tag, or commit to read the file from.

        Returns:
            The file contents as a string.
        """
        raise NotImplementedError

    @abstractmethod
    def search_code(self, repo_ref: RepoRef, query: str) -> list[dict[str, Any]]:
        """Search code within the repo, literal and/or semantic.

        Args:
            repo_ref: The repository to search within.
            query: The search query (error string, symbol name, etc.).

        Returns:
            A list of search results, each describing a matching
            location (e.g. path, line number, snippet).
        """
        raise NotImplementedError

    @abstractmethod
    def open_pull_request(
        self,
        repo_ref: RepoRef,
        branch: str,
        title: str,
        body: str,
        draft: bool,
    ) -> str:
        """Open a pull request against the repo.

        Args:
            repo_ref: The repository to open the pull request in.
            branch: The source branch containing the proposed changes.
            title: The pull request title.
            body: The pull request description.
            draft: Whether to open the pull request as a draft.

        Returns:
            The URL of the newly opened pull request.
        """
        raise NotImplementedError

    @abstractmethod
    def list_ci_runs(self, repo_ref: RepoRef, branch: str) -> list[dict[str, Any]]:
        """List CI runs for a branch, for flaky-test triage.

        Args:
            repo_ref: The repository whose CI runs to list.
            branch: The branch to list CI runs for.

        Returns:
            A list of CI run records (e.g. status, timestamp, test
            results summary).
        """
        raise NotImplementedError
