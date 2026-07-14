"""Literal code search via ripgrep (SPEC.md §6 Stage 3).

Runs `rg` over a local repo checkout for error strings and symbol
names. Falls back to a pure-Python scan if `rg` isn't on PATH, so
this module has no hard external dependency.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Union


@dataclass
class LiteralMatch:
    """A single literal search hit."""

    path: str
    line: int
    snippet: str


def search(repo_path: Union[str, Path], query: str, max_results: int = 50) -> list[LiteralMatch]:
    """Literal search for `query` under `repo_path`.

    Args:
        repo_path: Local path to a repo checkout.
        query: Literal string to search for (error text, symbol name).
        max_results: Cap on the number of matches returned.

    Returns:
        Matching (path, line, snippet) hits, relative to `repo_path`.
    """
    repo_path = Path(repo_path)
    try:
        result = subprocess.run(
            [
                "rg",
                "--line-number",
                "--no-heading",
                "--color=never",
                "-m",
                str(max_results),
                "--",
                query,
                ".",
            ],
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=30,
        )
        raw_lines = result.stdout.splitlines()
    except (FileNotFoundError, subprocess.TimeoutExpired):
        raw_lines = _python_scan(repo_path, query)

    matches: list[LiteralMatch] = []
    for line in raw_lines[:max_results]:
        parts = line.split(":", 2)
        if len(parts) != 3 or not parts[1].isdigit():
            continue
        path, line_no, snippet = parts
        matches.append(
            LiteralMatch(path=path.lstrip("./"), line=int(line_no), snippet=snippet.strip())
        )
    return matches


def _python_scan(repo_path: Path, query: str) -> list[str]:
    lines: list[str] = []
    for f in repo_path.rglob("*"):
        if not f.is_file() or ".git" in f.parts:
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for i, line in enumerate(text.splitlines(), start=1):
            if query in line:
                lines.append(f"{f.relative_to(repo_path)}:{i}:{line}")
    return lines
