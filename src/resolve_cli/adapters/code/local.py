"""LocalCode adapter — filesystem-backed CodeHostAdapter (SPEC.md §5.2, §14 step 1).

Reads repo fixtures directly from disk. No network, no MCP server. This
unblocks all downstream pipeline work (Stage 3-6) without a real code
host connection. Repos are identified by ``RepoRef.slug``, resolved
either as an absolute path or relative to ``root_dir``.
"""

from __future__ import annotations

import itertools
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional, Union

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.retrieval import ripgrep
from resolve_cli.types import RepoRef


class LocalCode(CodeHostAdapter):
    """A CodeHostAdapter backed by local filesystem fixtures.

    ``RepoRef.slug`` is resolved as a path: absolute paths are used
    as-is, relative paths are resolved against ``root_dir``. If the
    resolved directory is a git repo, ``ref`` is honored via
    ``git checkout`` / ``git show``; otherwise ``ref`` is ignored and
    the working tree is read as-is.
    """

    def __init__(
        self,
        root_dir: Union[str, Path] = ".",
        work_dir: Optional[Union[str, Path]] = None,
    ) -> None:
        self.root_dir = Path(root_dir)
        if work_dir is None:
            work_dir = Path(".resolve") / "local_code_workdir"
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)
        self._pr_counter = itertools.count(1)
        self.opened_prs: dict[str, list[dict[str, Any]]] = {}
        self.pushed_branches: dict[str, dict[str, str]] = {}

    def _repo_path(self, repo_ref: RepoRef) -> Path:
        candidate = Path(repo_ref.slug)
        if not candidate.is_absolute():
            candidate = self.root_dir / candidate
        if not candidate.exists():
            raise FileNotFoundError(
                f"Local repo fixture not found for {repo_ref.host}/{repo_ref.slug}: {candidate}"
            )
        return candidate

    @staticmethod
    def _is_git_repo(path: Path) -> bool:
        return (path / ".git").exists()

    def clone_or_fetch_repo(self, repo_ref: RepoRef, ref: str) -> str:
        src = self._repo_path(repo_ref)
        dest = self.work_dir / repo_ref.slug.replace("/", "__").replace("\\", "__")
        if dest.exists():
            shutil.rmtree(dest)
        shutil.copytree(src, dest)
        if self._is_git_repo(dest) and ref not in ("HEAD", ""):
            subprocess.run(
                ["git", "checkout", ref],
                cwd=dest,
                capture_output=True,
                text=True,
            )
        return str(dest)

    def commit_and_push(
        self,
        repo_ref: RepoRef,
        branch: str,
        base_ref: str,
        diff: str,
        commit_message: str,
    ) -> None:
        repo_path = self._repo_path(repo_ref)

        if self._is_git_repo(repo_path):
            # Resolve the starting point to a concrete commit before
            # switching branches — `base_ref` may be the symbolic "HEAD",
            # which would otherwise point at the new branch's tip by the
            # time we go to restore it below.
            original = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=repo_path, capture_output=True, text=True
            ).stdout.strip()

            subprocess.run(
                ["git", "checkout", "-B", branch, base_ref],
                cwd=repo_path,
                capture_output=True,
                text=True,
            )
            if diff.strip():
                applied = subprocess.run(
                    ["git", "apply", "--whitespace=fix", "-"],
                    cwd=repo_path,
                    input=diff,
                    capture_output=True,
                    text=True,
                )
                if applied.returncode != 0:
                    subprocess.run(
                        ["patch", "-p1", "--forward", "--batch"],
                        cwd=repo_path,
                        input=diff,
                        capture_output=True,
                        text=True,
                    )
                subprocess.run(["git", "add", "-A"], cwd=repo_path, capture_output=True, text=True)
                subprocess.run(
                    [
                        "git",
                        "-c",
                        "user.email=resolve@local",
                        "-c",
                        "user.name=Resolve",
                        "commit",
                        "-q",
                        "-m",
                        commit_message,
                    ],
                    cwd=repo_path,
                    capture_output=True,
                    text=True,
                )
            if original:
                subprocess.run(["git", "checkout", original], cwd=repo_path, capture_output=True, text=True)

        # No real remote for a filesystem fixture — record the intent so
        # tests/callers can introspect what would have been pushed.
        self.pushed_branches.setdefault(repo_ref.slug, {})[branch] = commit_message

    def get_file(self, repo_ref: RepoRef, path: str, ref: str) -> str:
        repo_path = self._repo_path(repo_ref)
        if self._is_git_repo(repo_path) and ref not in ("HEAD", ""):
            result = subprocess.run(
                ["git", "show", f"{ref}:{path}"],
                cwd=repo_path,
                capture_output=True,
                text=True,
            )
            if result.returncode == 0:
                return result.stdout
        file_path = repo_path / path
        if not file_path.exists():
            raise FileNotFoundError(f"{path} not found in {repo_ref.host}/{repo_ref.slug}")
        return file_path.read_text(encoding="utf-8")

    def search_code(self, repo_ref: RepoRef, query: str) -> list[dict[str, Any]]:
        repo_path = self._repo_path(repo_ref)
        matches = ripgrep.search(repo_path, query)
        return [
            {"path": match.path, "line": match.line, "snippet": match.snippet} for match in matches
        ]

    def open_pull_request(
        self,
        repo_ref: RepoRef,
        branch: str,
        title: str,
        body: str,
        draft: bool,
    ) -> str:
        pr_number = next(self._pr_counter)
        record = {
            "number": pr_number,
            "branch": branch,
            "title": title,
            "body": body,
            "draft": draft,
        }
        self.opened_prs.setdefault(repo_ref.slug, []).append(record)

        pr_dir = self.work_dir / "_local_prs" / repo_ref.slug.replace("/", "__")
        pr_dir.mkdir(parents=True, exist_ok=True)
        (pr_dir / f"{pr_number}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")

        return f"local://{repo_ref.slug}/pulls/{pr_number}"

    def list_ci_runs(self, repo_ref: RepoRef, branch: str) -> list[dict[str, Any]]:
        repo_path = self._repo_path(repo_ref)
        ci_file = repo_path / ".ci_runs.json"
        if not ci_file.exists():
            return []
        data = json.loads(ci_file.read_text(encoding="utf-8"))
        return [run for run in data if run.get("branch") == branch]
