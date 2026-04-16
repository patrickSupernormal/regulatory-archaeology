#!/usr/bin/env python3
"""Preflight environment check for the regulatory-archaeology pipeline.

Verifies that all required and optional dependencies are available before
running the pipeline. Prints a coloured status table (green/red) with
remediation hints for any missing requirements.

Checks:
  - Python version >= 3.11
  - pandoc available on PATH
  - Jurisdiction config file parseable
  - Output directory writable
  - (optional) claude CLI available for extraction step
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import sys
from pathlib import Path

import yaml  # type: ignore[import-untyped]

_REPO_ROOT = Path(__file__).resolve().parent.parent
_DEFAULT_CONFIG = _REPO_ROOT / "config" / "jurisdictions" / "au_federal.yaml"

# ANSI colour codes
_GREEN = "\033[32m"
_RED = "\033[31m"
_YELLOW = "\033[33m"
_BOLD = "\033[1m"
_RESET = "\033[0m"


def _supports_colour() -> bool:
    """Check whether stdout supports ANSI colour output."""
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FORCE_COLOR"):
        return True
    return hasattr(sys.stdout, "isatty") and sys.stdout.isatty()


def _colour(text: str, code: str, *, use_colour: bool = True) -> str:
    """Wrap text in ANSI colour codes if colour is supported."""
    if not use_colour:
        return text
    return f"{code}{text}{_RESET}"


class CheckResult:
    """Result of a single preflight check."""

    def __init__(
        self,
        name: str,
        passed: bool,
        detail: str,
        required: bool = True,
        remediation: str | None = None,
    ) -> None:
        self.name = name
        self.passed = passed
        self.detail = detail
        self.required = required
        self.remediation = remediation

    def to_dict(self) -> dict:
        d: dict = {
            "name": self.name,
            "passed": self.passed,
            "detail": self.detail,
            "required": self.required,
        }
        if self.remediation:
            d["remediation"] = self.remediation
        return d


def check_python_version() -> CheckResult:
    """Verify Python >= 3.11."""
    major, minor = sys.version_info[:2]
    version_str = f"{major}.{minor}.{sys.version_info[2]}"
    if (major, minor) >= (3, 11):
        return CheckResult("Python version", True, version_str)
    return CheckResult(
        "Python version",
        False,
        f"{version_str} (requires >= 3.11)",
        remediation="Install Python 3.11+: https://www.python.org/downloads/",
    )


def check_pandoc() -> CheckResult:
    """Verify pandoc is available on PATH."""
    pandoc_path = shutil.which("pandoc")
    if pandoc_path is not None:
        return CheckResult("pandoc", True, pandoc_path)
    system = platform.system()
    if system == "Darwin":
        hint = "brew install pandoc"
    elif system == "Linux":
        hint = "sudo apt-get install pandoc  (Debian/Ubuntu)"
    else:
        hint = "https://pandoc.org/installing.html"
    return CheckResult(
        "pandoc",
        False,
        "not found on PATH",
        remediation=f"Install pandoc: {hint}",
    )


def check_config(config_path: Path) -> CheckResult:
    """Verify the jurisdiction config YAML is parseable."""
    if not config_path.exists():
        return CheckResult(
            "source config",
            False,
            f"not found: {config_path}",
            remediation="Ensure the config file exists at the specified path.",
        )
    try:
        data = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return CheckResult(
                "source config",
                False,
                "file did not parse as a YAML dict",
                remediation=f"Check the format of {config_path}",
            )
        # Verify required keys
        required_keys = ["api_base", "query_filter", "url_template"]
        missing = [k for k in required_keys if k not in data]
        if missing:
            return CheckResult(
                "source config",
                False,
                f"missing required keys: {', '.join(missing)}",
                remediation=f"Add the missing keys to {config_path}",
            )
        return CheckResult(
            "source config",
            True,
            f"{config_path.name} ({len(data)} keys)",
        )
    except yaml.YAMLError as exc:
        return CheckResult(
            "source config",
            False,
            f"parse error: {exc}",
            remediation=f"Fix YAML syntax in {config_path}",
        )


def check_output_dir(output_dir: Path) -> CheckResult:
    """Verify the output directory is writable."""
    try:
        output_dir.mkdir(parents=True, exist_ok=True)
        # Test write access
        test_file = output_dir / ".doctor_test"
        test_file.write_text("test", encoding="utf-8")
        test_file.unlink()
        return CheckResult("output directory", True, str(output_dir))
    except PermissionError:
        return CheckResult(
            "output directory",
            False,
            f"not writable: {output_dir}",
            remediation=f"Check permissions on {output_dir}",
        )
    except Exception as exc:  # noqa: BLE001
        return CheckResult(
            "output directory",
            False,
            f"error: {exc}",
            remediation=f"Ensure {output_dir} is accessible",
        )


def check_claude_cli() -> CheckResult:
    """Check whether the claude CLI is available (optional)."""
    claude_path = shutil.which("claude")
    if claude_path is not None:
        return CheckResult(
            "claude CLI",
            True,
            claude_path,
            required=False,
        )
    return CheckResult(
        "claude CLI",
        False,
        "not found on PATH",
        required=False,
        remediation=(
            "Install Claude Code for extraction: "
            "https://docs.anthropic.com/en/docs/claude-code"
        ),
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preflight environment check for the regulatory-archaeology pipeline.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./output"),
        help="Output directory to check (default: ./output/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=_DEFAULT_CONFIG,
        help="Path to jurisdiction config YAML to verify.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        dest="json_output",
        help="Output results as JSON (for CI use).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    use_colour = _supports_colour() and not args.json_output

    results = [
        check_python_version(),
        check_pandoc(),
        check_config(args.config),
        check_output_dir(args.output_dir),
        check_claude_cli(),
    ]

    if args.json_output:
        output = {
            "passed": all(r.passed for r in results if r.required),
            "checks": [r.to_dict() for r in results],
        }
        print(json.dumps(output, indent=2))
        if not output["passed"]:
            sys.exit(1)
        return

    # Print coloured table
    print()
    print(_colour("regulatory-archaeology preflight check", _BOLD, use_colour=use_colour))
    print()

    name_width = max(len(r.name) for r in results)
    any_required_failed = False

    for r in results:
        if r.passed:
            status = _colour("PASS", _GREEN, use_colour=use_colour)
        elif r.required:
            status = _colour("FAIL", _RED, use_colour=use_colour)
            any_required_failed = True
        else:
            status = _colour("SKIP", _YELLOW, use_colour=use_colour)

        req_marker = "" if r.required else " (optional)"
        print(f"  {r.name:<{name_width}}  {status}  {r.detail}{req_marker}")

        if not r.passed and r.remediation:
            print(f"  {'':>{name_width}}        -> {r.remediation}")

    print()
    if any_required_failed:
        print(_colour("Some required checks failed.", _RED, use_colour=use_colour))
        sys.exit(1)
    else:
        print(_colour("All required checks passed.", _GREEN, use_colour=use_colour))


if __name__ == "__main__":
    main()
