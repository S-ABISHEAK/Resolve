"""Semantic code search over function signatures and docstrings (SPEC.md §6 Stage 3).

`sentence-transformers` is an optional dependency
(`resolve-cli[retrieval]`) so importing this module never requires the
ML stack. When it isn't installed, semantic search degrades to a
lexical term-overlap ranking rather than failing outright — hybrid
retrieval should still work, just with a weaker semantic signal.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Union


@dataclass
class SemanticMatch:
    """A single semantic search hit."""

    path: str
    line: int
    signature: str
    score: float


def collect_signatures(repo_path: Union[str, Path]) -> list[tuple[str, int, str]]:
    """Collect (path, line, "name(args) docstring") for every Python def/class.

    Only Python is supported for now (SPEC §14 build order builds
    Python first); other languages simply contribute no candidates.
    """
    repo_path = Path(repo_path)
    entries: list[tuple[str, int, str]] = []
    for f in repo_path.rglob("*.py"):
        if ".git" in f.parts:
            continue
        for line, signature in _extract_signatures(f):
            entries.append((str(f.relative_to(repo_path)), line, signature))
    return entries


def _extract_signatures(file_path: Path) -> list[tuple[int, str]]:
    try:
        tree = ast.parse(file_path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError, OSError):
        return []

    signatures: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            docstring = ast.get_docstring(node) or ""
            args = ""
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                args = ", ".join(a.arg for a in node.args.args)
            text = f"{node.name}({args}) {docstring}".strip()
            signatures.append((node.lineno, text))
    return signatures


def semantic_search(repo_path: Union[str, Path], query: str, top_k: int = 5) -> list[SemanticMatch]:
    """Rank collected function/class signatures against `query`.

    Uses sentence-transformer embeddings when available, otherwise
    falls back to lexical term overlap.
    """
    entries = collect_signatures(repo_path)
    if not entries:
        return []

    try:
        return _embedding_rank(entries, query, top_k)
    except ImportError:
        return _lexical_rank(entries, query, top_k)


def _embedding_rank(
    entries: list[tuple[str, int, str]], query: str, top_k: int
) -> list[SemanticMatch]:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer("all-MiniLM-L6-v2")
    texts = [signature for _, _, signature in entries]
    doc_embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
    query_embedding = model.encode([query], convert_to_numpy=True, normalize_embeddings=True)[0]
    scores = doc_embeddings @ query_embedding

    ranked_idx = scores.argsort()[::-1][:top_k]
    return [
        SemanticMatch(
            path=entries[i][0], line=entries[i][1], signature=entries[i][2], score=float(scores[i])
        )
        for i in ranked_idx
    ]


def _lexical_rank(
    entries: list[tuple[str, int, str]], query: str, top_k: int
) -> list[SemanticMatch]:
    query_terms = set(re.findall(r"[a-zA-Z0-9_]+", query.lower()))
    if not query_terms:
        return []

    scored: list[tuple[float, str, int, str]] = []
    for path, line, signature in entries:
        signature_terms = set(re.findall(r"[a-zA-Z0-9_]+", signature.lower()))
        overlap = len(query_terms & signature_terms)
        if overlap:
            scored.append((overlap / len(query_terms), path, line, signature))

    scored.sort(key=lambda t: t[0], reverse=True)
    return [
        SemanticMatch(path=path, line=line, signature=signature, score=score)
        for score, path, line, signature in scored[:top_k]
    ]
