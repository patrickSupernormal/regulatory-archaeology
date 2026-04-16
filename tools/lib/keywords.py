"""Keyword tier data loader for legislation scanning.

Loads keyword tiers from YAML data files in ``config/keywords/``.
Keywords are used by the scanning pipeline to grep converted legislation
text for AI/automated-decision-making provisions.

Keyword tiers:
    - ``strong``: High-confidence signals (e.g. "artificial intelligence",
      "automated decision-making"). A match here almost certainly means
      the legislation contains relevant provisions.
    - ``medium``: Moderate-confidence signals (e.g. "algorithm", "profiling").
      These require human review to confirm relevance.

The YAML data format separates keyword definitions from pipeline code,
making it easy to add jurisdiction-specific keyword sets or update the
keyword list without touching Python.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

# Default config directory relative to the repo root
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_CONFIG_DIR = _REPO_ROOT / "config" / "keywords"


class KeywordLoadError(Exception):
    """Raised when keyword data cannot be loaded or is malformed."""


def _validate_tier(name: str, patterns: Any) -> list[str]:
    """Validate that a tier value is a list of strings."""
    if not isinstance(patterns, list):
        raise KeywordLoadError(
            f"Expected a list for tier '{name}', got {type(patterns).__name__}"
        )
    for i, p in enumerate(patterns):
        if not isinstance(p, str):
            raise KeywordLoadError(
                f"Tier '{name}' item {i} is {type(p).__name__}, expected str"
            )
    return patterns


def load_keyword_file(path: Path) -> dict[str, list[str]]:
    """Load a single keyword YAML file.

    Expected format::

        strong:
          - "automated decision[\\- ]?making"
          - "artificial intelligence"
        medium:
          - "\\\\balgorithm\\\\b"
          - "profiling"

    Args:
        path: Path to a YAML keyword file.

    Returns:
        Dict mapping tier names (e.g. "strong", "medium") to lists of
        regex pattern strings.

    Raises:
        KeywordLoadError: If the file is missing, empty, or malformed.
    """
    if not path.exists():
        raise KeywordLoadError(f"Keyword file not found: {path}")

    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise KeywordLoadError(f"Failed to parse {path}: {exc}") from exc

    if not isinstance(data, dict):
        raise KeywordLoadError(
            f"Expected a dict at top level of {path}, got {type(data).__name__}"
        )

    result: dict[str, list[str]] = {}
    for tier_name, patterns in data.items():
        result[tier_name] = _validate_tier(tier_name, patterns)

    return result


def load_keywords(
    name: str = "ai_governance",
    config_dir: Path | None = None,
) -> dict[str, list[str]]:
    """Load keyword tiers by name from the config directory.

    Looks for ``{config_dir}/{name}.yaml``. The default config directory
    is ``config/keywords/`` relative to the repository root.

    Args:
        name: Keyword set name (filename without extension).
        config_dir: Override the default config directory.

    Returns:
        Dict mapping tier names to lists of regex pattern strings.

    Raises:
        KeywordLoadError: If the file is missing or malformed.
    """
    directory = config_dir if config_dir is not None else _DEFAULT_CONFIG_DIR
    path = directory / f"{name}.yaml"
    return load_keyword_file(path)


def all_patterns(tiers: dict[str, list[str]]) -> list[str]:
    """Flatten all tiers into a single list of patterns.

    Preserves order: earlier tiers come first. This matches the convention
    in the scanning pipeline where strong patterns are checked before
    medium patterns.
    """
    result: list[str] = []
    for patterns in tiers.values():
        result.extend(patterns)
    return result
