"""Language/tooling detection from manifest files (SPEC.md §6, Stage 5).

Given a checked-out repo directory, figures out which build/test
tooling applies and returns a ``LanguageProfile`` describing how to
install dependencies and run the test suite inside the verification
container. Python and Node are supported first (SPEC §14 step 3);
detection for other ecosystems is left unimplemented on purpose so
callers degrade to a clear "unsupported" signal rather than guessing.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union


@dataclass
class LanguageProfile:
    """Detected build/test tooling for a repo."""

    language: str
    manifest_file: str
    docker_image: str
    install_command: list[str]
    test_command: list[str]


def detect_language(repo_path: Union[str, Path]) -> Optional[LanguageProfile]:
    """Detect a repo's language/tooling from its manifest files.

    Checks, in order: Python (``pyproject.toml`` / ``requirements.txt``
    / ``setup.py``), then Node (``package.json``).

    Args:
        repo_path: Path to the checked-out repo.

    Returns:
        A ``LanguageProfile`` if a supported ecosystem is detected,
        otherwise ``None``.
    """
    repo_path = Path(repo_path)

    python_profile = _detect_python(repo_path)
    if python_profile is not None:
        return python_profile

    node_profile = _detect_node(repo_path)
    if node_profile is not None:
        return node_profile

    return None


def _detect_python(repo_path: Path) -> Optional[LanguageProfile]:
    has_pyproject = (repo_path / "pyproject.toml").exists()
    has_requirements = (repo_path / "requirements.txt").exists()
    has_setup_py = (repo_path / "setup.py").exists()

    if not (has_pyproject or has_requirements or has_setup_py):
        return None

    install_command = ["pip", "install", "--quiet", "pytest"]
    if has_requirements:
        install_command += ["-r", "requirements.txt"]
    if has_pyproject or has_setup_py:
        install_command += ["-e", "."]

    manifest_file = "pyproject.toml" if has_pyproject else (
        "setup.py" if has_setup_py else "requirements.txt"
    )

    return LanguageProfile(
        language="python",
        manifest_file=manifest_file,
        docker_image="python:3.12-slim",
        install_command=install_command,
        test_command=["pytest", "-q"],
    )


def _detect_node(repo_path: Path) -> Optional[LanguageProfile]:
    manifest = repo_path / "package.json"
    if not manifest.exists():
        return None

    try:
        pkg = json.loads(manifest.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        pkg = {}

    has_lockfile = (repo_path / "package-lock.json").exists()
    install_command = ["npm", "ci"] if has_lockfile else ["npm", "install"]

    scripts = pkg.get("scripts", {}) if isinstance(pkg, dict) else {}
    if "test" in scripts:
        test_command = ["npm", "test", "--silent"]
    else:
        test_command = ["npx", "--yes", "jest", "--ci"]

    return LanguageProfile(
        language="node",
        manifest_file="package.json",
        docker_image="node:20-slim",
        install_command=install_command,
        test_command=test_command,
    )
