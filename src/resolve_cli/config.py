"""Config loader and validation for resolve.config.yaml (SPEC.md §8).

The typed models in this module are part of the shared contract between
both halves of the project — their shape must stay stable. The loader
logic itself (``load_config``) is owned by Person A and may evolve
freely as long as the return type does not change shape.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional, Union

from ruamel.yaml import YAML


@dataclass
class TrackerConfig:
    """A single configured ticket tracker adapter."""

    name: str
    type: str
    mcp_server: str
    default: bool = False


@dataclass
class RepoHostConfig:
    """A single configured code hosting adapter."""

    name: str
    type: str
    mcp_server: str
    default: bool = False


@dataclass
class MappingMatch:
    """Match criteria for a ticket-to-repo mapping.

    Exactly one of ``project`` or ``component`` is expected to be set
    per SPEC §8, but both are represented so a mapping can match on
    either or both.
    """

    tracker: str
    project: Optional[str] = None
    component: Optional[str] = None


@dataclass
class MappingRepo:
    """The repo target of a ticket-to-repo mapping."""

    host: str
    slug: str


@dataclass
class Mapping:
    """A single ticket-project-or-component to repo mapping."""

    match: MappingMatch
    repo: MappingRepo


@dataclass
class Policy:
    """Behavior tuning knobs (SPEC §8, `policy`)."""

    classification_threshold: float = 0.75
    locate_confidence_threshold: float = 0.60
    auto_open_pr: bool = True
    auto_transition_ticket: bool = True
    in_review_status: str = "In Review"
    max_retry_on_verify_fail: int = 1


@dataclass
class ResolveConfig:
    """Top-level typed representation of resolve.config.yaml."""

    version: int
    trackers: list[TrackerConfig] = field(default_factory=list)
    repos: list[RepoHostConfig] = field(default_factory=list)
    mappings: list[Mapping] = field(default_factory=list)
    policy: Policy = field(default_factory=Policy)
    enabled_categories: list[str] = field(default_factory=list)


def load_config(path: Union[str, Path]) -> ResolveConfig:
    """Load and validate a resolve.config.yaml file.

    Args:
        path: Path to the YAML config file.

    Returns:
        A validated, typed ``ResolveConfig`` instance.

    Raises:
        FileNotFoundError: If ``path`` does not exist.
        ValueError: If the file is missing required fields or contains
            invalid values.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"Config file not found: {path}")

    yaml = YAML(typ="safe")
    raw = yaml.load(path.read_text(encoding="utf-8"))

    if raw is None or "version" not in raw:
        raise ValueError(f"Config file missing required 'version' field: {path}")

    trackers = [TrackerConfig(**t) for t in raw.get("trackers", [])]
    repos = [RepoHostConfig(**r) for r in raw.get("repos", [])]

    mappings = [
        Mapping(
            match=MappingMatch(**m["match"]),
            repo=MappingRepo(**m["repo"]),
        )
        for m in raw.get("mappings", [])
    ]

    policy_raw = raw.get("policy", {})
    policy = Policy(**policy_raw)

    enabled_categories = list(raw.get("enabled_categories", []))

    return ResolveConfig(
        version=raw["version"],
        trackers=trackers,
        repos=repos,
        mappings=mappings,
        policy=policy,
        enabled_categories=enabled_categories,
    )
