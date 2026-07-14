"""GitHubCode adapter — CodeHostAdapter over the GitHub MCP Server (SPEC.md §5.2, §14 step 6).

Talks to a configured GitHub MCP server (``RepoHostConfig.mcp_server``,
a `streamable-http` MCP endpoint) for all API-shaped operations:
reading files, searching code, opening PRs, listing CI runs, and
pushing commits. Bulk repo checkout (``clone_or_fetch_repo``) uses
`git` directly over an authenticated HTTPS URL instead of fetching
every file one-by-one through MCP, which doesn't scale to a real
working tree.

Tool names assumed to be exposed by the server (github/github-mcp-server,
`repos` + `pull_requests` + `actions` toolsets):
``get_file_contents``, ``search_code``, ``create_branch``,
``push_files``, ``create_pull_request``, ``list_workflow_runs``.
This has not been exercised against a live server in this environment
(no MCP endpoint/credentials available) — verify tool names/shapes
against the actual configured server before relying on it in
production, and adjust ``_call_tool`` call sites if they differ.

Auth: reads a token from ``GITHUB_TOKEN`` or
``GITHUB_PERSONAL_ACCESS_TOKEN`` (SPEC §12 — secrets come from
environment variables, never config files) and sends it as an
``Authorization: Bearer`` header on the MCP connection.
"""

from __future__ import annotations

import asyncio
import base64
import json
import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Optional, Union

from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

from resolve_cli.adapters.code.base import CodeHostAdapter
from resolve_cli.types import RepoRef

_ADDED_FILE_RE = re.compile(r"^\+\+\+ b/(.+)$", re.MULTILINE)
_DELETED_FILE_MARKER_RE = re.compile(r"^--- a/(.+)$\n\+\+\+ /dev/null$", re.MULTILINE)


class GitHubCode(CodeHostAdapter):
    """A CodeHostAdapter backed by a GitHub MCP server + local git."""

    def __init__(
        self,
        mcp_server_url: str,
        work_dir: Optional[Union[str, Path]] = None,
        default_base_branch: str = "main",
        token_env_vars: tuple[str, ...] = ("GITHUB_TOKEN", "GITHUB_PERSONAL_ACCESS_TOKEN"),
    ) -> None:
        self.mcp_server_url = mcp_server_url
        self.default_base_branch = default_base_branch
        self._token = next(
            (os.environ[var] for var in token_env_vars if os.environ.get(var)), None
        )
        if work_dir is None:
            work_dir = Path(".resolve") / "github_code_workdir"
        self.work_dir = Path(work_dir)
        self.work_dir.mkdir(parents=True, exist_ok=True)

    # -- CodeHostAdapter --------------------------------------------------

    def clone_or_fetch_repo(self, repo_ref: RepoRef, ref: str) -> str:
        owner, repo = _split_slug(repo_ref.slug)
        dest = self.work_dir / f"{owner}__{repo}"
        clone_url = self._authenticated_clone_url(owner, repo)

        if dest.exists():
            subprocess.run(["git", "fetch", "--all", "--quiet"], cwd=dest, capture_output=True, text=True)
        else:
            subprocess.run(
                ["git", "clone", "--quiet", clone_url, str(dest)], capture_output=True, text=True
            )

        if ref not in ("HEAD", ""):
            subprocess.run(["git", "checkout", "--quiet", ref], cwd=dest, capture_output=True, text=True)
        return str(dest)

    def get_file(self, repo_ref: RepoRef, path: str, ref: str) -> str:
        owner, repo = _split_slug(repo_ref.slug)
        result = self._call_tool(
            "get_file_contents", {"owner": owner, "repo": repo, "path": path, "ref": ref}
        )
        return _decode_file_content(result)

    def search_code(self, repo_ref: RepoRef, query: str) -> list[dict[str, Any]]:
        owner, repo = _split_slug(repo_ref.slug)
        result = self._call_tool("search_code", {"q": f"{query} repo:{owner}/{repo}"})
        items = result.get("items", []) if isinstance(result, dict) else result
        matches: list[dict[str, Any]] = []
        for item in items or []:
            matches.append(
                {
                    "path": item.get("path"),
                    "line": item.get("line", 0),
                    "snippet": item.get("text_matches", item.get("snippet", "")),
                }
            )
        return matches

    def commit_and_push(
        self,
        repo_ref: RepoRef,
        branch: str,
        base_ref: str,
        diff: str,
        commit_message: str,
    ) -> None:
        owner, repo = _split_slug(repo_ref.slug)
        base_ref = base_ref if base_ref not in ("HEAD", "") else self.default_base_branch

        local_path = Path(self.clone_or_fetch_repo(repo_ref, base_ref))
        changed_files = _apply_diff_and_collect(local_path, diff)
        if not changed_files:
            return

        self._call_tool(
            "create_branch", {"owner": owner, "repo": repo, "branch": branch, "from_branch": base_ref}
        )
        self._call_tool(
            "push_files",
            {
                "owner": owner,
                "repo": repo,
                "branch": branch,
                "message": commit_message,
                "files": [{"path": path, "content": content} for path, content in changed_files],
            },
        )

    def open_pull_request(
        self,
        repo_ref: RepoRef,
        branch: str,
        title: str,
        body: str,
        draft: bool,
    ) -> str:
        owner, repo = _split_slug(repo_ref.slug)
        result = self._call_tool(
            "create_pull_request",
            {
                "owner": owner,
                "repo": repo,
                "title": title,
                "body": body,
                "head": branch,
                "base": self.default_base_branch,
                "draft": draft,
            },
        )
        url = result.get("html_url") or result.get("url") if isinstance(result, dict) else None
        if not url:
            raise RuntimeError(f"create_pull_request did not return a PR URL: {result!r}")
        return url

    def list_ci_runs(self, repo_ref: RepoRef, branch: str) -> list[dict[str, Any]]:
        owner, repo = _split_slug(repo_ref.slug)
        result = self._call_tool(
            "list_workflow_runs", {"owner": owner, "repo": repo, "branch": branch}
        )
        runs = result.get("workflow_runs", []) if isinstance(result, dict) else result
        return list(runs or [])

    # -- MCP plumbing -------------------------------------------------------

    def _call_tool(self, name: str, arguments: dict[str, Any]) -> Any:
        return asyncio.run(self._call_tool_async(name, arguments))

    async def _call_tool_async(self, name: str, arguments: dict[str, Any]) -> Any:
        headers = {"Authorization": f"Bearer {self._token}"} if self._token else {}
        async with streamablehttp_client(self.mcp_server_url, headers=headers) as (
            read_stream,
            write_stream,
            _get_session_id,
        ):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)
                if result.isError:
                    raise RuntimeError(f"MCP tool '{name}' failed: {_tool_result_text(result)}")
                return _parse_tool_result(result)

    def _authenticated_clone_url(self, owner: str, repo: str) -> str:
        if self._token:
            return f"https://{self._token}@github.com/{owner}/{repo}.git"
        return f"https://github.com/{owner}/{repo}.git"


def _split_slug(slug: str) -> tuple[str, str]:
    owner, _, repo = slug.partition("/")
    if not owner or not repo:
        raise ValueError(f"Expected RepoRef.slug in 'owner/repo' form, got: {slug!r}")
    return owner, repo


def _decode_file_content(result: Any) -> str:
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        content = result.get("content", "")
        encoding = result.get("encoding")
        if encoding == "base64":
            return base64.b64decode(content).decode("utf-8")
        return content
    raise ValueError(f"Unexpected get_file_contents response shape: {result!r}")


def _tool_result_text(result: Any) -> str:
    parts = []
    for block in getattr(result, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            parts.append(text)
    return " ".join(parts) or repr(result)


def _parse_tool_result(result: Any) -> Any:
    if result.structuredContent is not None:
        return result.structuredContent
    text = _tool_result_text(result)
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return text


def _apply_diff_and_collect(repo_path: Path, diff: str) -> list[tuple[str, str]]:
    """Apply `diff` to a local checkout and return (path, new_content) for every changed file.

    The GitHub MCP server's write tools (push_files) take full file
    content per push rather than a diff, so a local git checkout is
    used purely as a computation step to determine post-diff content.
    """
    if not diff.strip():
        return []

    is_git_repo = (repo_path / ".git").exists()
    applied = False
    if is_git_repo:
        result = subprocess.run(
            ["git", "apply", "--whitespace=fix", "-"],
            cwd=repo_path,
            input=diff,
            capture_output=True,
            text=True,
        )
        applied = result.returncode == 0

    if not applied:
        result = subprocess.run(
            ["patch", "-p1", "--forward", "--batch"],
            cwd=repo_path,
            input=diff,
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Failed to apply diff before push: {result.stdout}{result.stderr}")

    changed_paths = sorted(set(_ADDED_FILE_RE.findall(diff)))
    files: list[tuple[str, str]] = []
    for rel_path in changed_paths:
        file_path = repo_path / rel_path
        if file_path.exists():
            files.append((rel_path, file_path.read_text(encoding="utf-8")))
    return files
