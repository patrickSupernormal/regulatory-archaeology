#!/usr/bin/env python3
"""Reconcile title-keyword and full-text scan results into a scored candidate list.

Merges the candidate manifest (step 01) with the full-text match results
(step 03) into a single prioritised, scored list for extraction. Validates
any existing extraction JSON files against the extraction schema.

Scoring:
  - Title-tier 1: +100 (core regulatory acts)
  - Title-tier 2: +50
  - Title-tier 3: +20
  - Strong keyword match: +10 per hit (capped at +100)
  - Medium keyword match: +2 per hit (capped at +40)

Final tier assignment:
  T1 (score >= 80): must extract
  T2 (score >= 30): should extract
  T3 (score >= 10): scan for provisions, skip if clean
  drop (score < 10): exclude

This script is step 4 of the regulatory-archaeology pipeline.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml  # type: ignore[import-untyped]

try:
    import jsonschema  # type: ignore[import-untyped]
except ImportError:
    jsonschema = None  # type: ignore[assignment]

TIER_THRESHOLDS = {1: 80, 2: 30, 3: 10}
STRONG_HIT_WEIGHT = 10
STRONG_HIT_CAP = 100
MEDIUM_HIT_WEIGHT = 2
MEDIUM_HIT_CAP = 40
TIER_BONUS = {1: 100, 2: 50, 3: 20}

# Locate the extraction schema relative to the repo root
_REPO_ROOT = Path(__file__).resolve().parent.parent
_SCHEMA_PATH = _REPO_ROOT / "prompts" / "schemas" / "extraction.schema.json"


@dataclass
class Candidate:
    """A reconciled candidate with combined scoring."""

    id: str
    name: str
    score: int = 0
    final_tier: int = 0
    title_tier: int | None = None
    title_keywords: list[str] = field(default_factory=list)
    strong_keyword_hits: int = 0
    medium_keyword_hits: int = 0
    matched_keywords: list[str] = field(default_factory=list)
    sample_snippet: str | None = None
    page_count: int | None = None
    size_bytes: int | None = None
    docx_urls: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def load_yaml(path: Path) -> dict:
    """Load a YAML file, returning an empty dict if missing."""
    if not path.exists():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    return data or {}


def load_extraction_schema() -> dict | None:
    """Load the JSON schema for extraction validation."""
    if not _SCHEMA_PATH.exists():
        return None
    return json.loads(_SCHEMA_PATH.read_text(encoding="utf-8"))


def validate_extractions(output_dir: Path, schema: dict) -> list[str]:
    """Validate any extraction JSON files against the schema.

    Looks for JSON files in output_dir/extractions/ and validates each.
    Returns a list of error messages (empty if all valid).
    """
    if jsonschema is None:
        return ["jsonschema package not installed; skipping validation"]

    extractions_dir = output_dir / "extractions"
    if not extractions_dir.exists():
        return []

    errors: list[str] = []
    for json_file in sorted(extractions_dir.glob("*.json")):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            errors.append(f"{json_file.name}: invalid JSON: {exc}")
            continue

        try:
            jsonschema.validate(instance=data, schema=schema)
        except jsonschema.ValidationError as exc:
            errors.append(f"{json_file.name}: schema violation: {exc.message}")

    return errors


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Reconcile keyword and full-text results into a scored candidate list.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./output"),
        help="Directory for output files (default: ./output/)",
    )
    parser.add_argument(
        "--validate-only",
        action="store_true",
        help="Only validate extraction JSON files against the schema, then exit.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir: Path = args.output_dir

    # Schema validation (always runs if extractions exist)
    schema = load_extraction_schema()
    if schema is not None:
        errors = validate_extractions(output_dir, schema)
        if errors:
            print("Extraction schema validation errors:")
            for err in errors:
                print(f"  FAIL: {err}")
            if args.validate_only:
                sys.exit(1)
            print()
            print(
                "WARNING: extraction validation failed. "
                "Fix the above errors before using extraction outputs."
            )
            print()
        elif (output_dir / "extractions").exists():
            count = len(list((output_dir / "extractions").glob("*.json")))
            if count > 0:
                print(f"Extraction validation: {count} file(s) passed")
            print()
    else:
        print("NOTE: extraction schema not found; skipping validation")
        print()

    if args.validate_only:
        return

    # Load input manifests
    kw_manifest = output_dir / "candidate_manifest.yaml"
    ft_matches = output_dir / "fulltext_matches.yaml"
    corpus_meta = output_dir / "full_corpus_manifest.yaml"
    output_path = output_dir / "phase2_candidates.yaml"

    kw_data = load_yaml(kw_manifest)
    ft_data = load_yaml(ft_matches)
    meta_data = load_yaml(corpus_meta)

    if not kw_data or not ft_data:
        print("Both manifests required. Run steps 01 and 03 first.")
        return

    # Build lookup from full corpus metadata
    meta_by_id: dict[str, dict] = {
        a["id"]: a for a in meta_data.get("acts", [])
    }

    candidates: dict[str, Candidate] = {}

    # Layer 1: title-keyword candidates with base score
    for row in kw_data.get("candidates", []):
        c = Candidate(id=row["id"], name=row["name"])
        c.title_tier = row["tier"]
        c.title_keywords = row.get("matched_keywords", []) or []
        c.page_count = row.get("page_count")
        c.size_bytes = row.get("size_bytes")
        c.score += TIER_BONUS.get(row["tier"], 0)
        c.notes.append(f"title-tier {row['tier']}: {', '.join(c.title_keywords)}")
        candidates[c.id] = c

    # Layer 2: full-text matches add score and create new candidates
    strong_kws = set(ft_data.get("meta", {}).get("strong_keywords", []))
    for row in ft_data.get("matched_acts", []):
        act_id = row["id"]
        if act_id not in candidates:
            c = Candidate(id=act_id, name=row["name"])
            candidates[act_id] = c
        else:
            c = candidates[act_id]

        per_kw = row.get("per_keyword", {}) or {}
        snippets = row.get("snippets", {}) or {}
        for kw, count in per_kw.items():
            if kw not in c.matched_keywords:
                c.matched_keywords.append(kw)
            if kw in strong_kws:
                c.strong_keyword_hits += count
            else:
                c.medium_keyword_hits += count

        strong_score = min(
            c.strong_keyword_hits * STRONG_HIT_WEIGHT, STRONG_HIT_CAP,
        )
        medium_score = min(
            c.medium_keyword_hits * MEDIUM_HIT_WEIGHT, MEDIUM_HIT_CAP,
        )
        c.score += strong_score + medium_score

        # Grab a representative snippet
        for kw in strong_kws:
            if kw in snippets and snippets[kw]:
                c.sample_snippet = snippets[kw][0]
                break
        if not c.sample_snippet and snippets:
            first_kw = next(iter(snippets))
            if snippets[first_kw]:
                c.sample_snippet = snippets[first_kw][0]

        c.notes.append(
            f"fulltext: {c.strong_keyword_hits} strong + "
            f"{c.medium_keyword_hits} medium hits"
        )

        if c.page_count is None and act_id in meta_by_id:
            meta = meta_by_id[act_id]
            c.page_count = meta.get("page_count")
            c.size_bytes = meta.get("size_bytes")
            c.docx_urls = list(meta.get("docx_urls") or [])

    # Attach docx_urls from corpus meta where missing
    for c in candidates.values():
        if not c.docx_urls and c.id in meta_by_id:
            c.docx_urls = list(meta_by_id[c.id].get("docx_urls") or [])

    # Flag title-only candidates
    for c in candidates.values():
        if (
            c.title_tier is not None
            and c.strong_keyword_hits == 0
            and c.medium_keyword_hits == 0
        ):
            c.notes.append("title-only: no full-text hits (review relevance)")

    # Assign final tier
    for c in candidates.values():
        if c.score >= TIER_THRESHOLDS[1]:
            c.final_tier = 1
        elif c.score >= TIER_THRESHOLDS[2]:
            c.final_tier = 2
        elif c.score >= TIER_THRESHOLDS[3]:
            c.final_tier = 3
        else:
            c.final_tier = 99  # drop

    # Sort: by final tier, then score desc, then name
    ordered = sorted(
        candidates.values(),
        key=lambda c: (c.final_tier, -c.score, c.name),
    )

    by_tier: dict[int, int] = {}
    total_pages = 0
    for c in ordered:
        if c.final_tier <= 3:
            by_tier[c.final_tier] = by_tier.get(c.final_tier, 0) + 1
            total_pages += c.page_count or 0

    manifest = {
        "meta": {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "scoring": {
                "title_tier_bonus": TIER_BONUS,
                "strong_hit_weight": STRONG_HIT_WEIGHT,
                "strong_hit_cap": STRONG_HIT_CAP,
                "medium_hit_weight": MEDIUM_HIT_WEIGHT,
                "medium_hit_cap": MEDIUM_HIT_CAP,
                "tier_thresholds": TIER_THRESHOLDS,
            },
            "total_candidates": sum(by_tier.values()),
            "dropped": sum(1 for c in ordered if c.final_tier == 99),
            "by_final_tier": by_tier,
            "total_pages_in_tier_1_3": total_pages,
        },
        "candidates": [
            asdict(c) for c in ordered if c.final_tier <= 3
        ],
        "dropped_low_score": [
            {"id": c.id, "name": c.name, "score": c.score, "notes": c.notes}
            for c in ordered if c.final_tier == 99
        ],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(manifest, fh, sort_keys=False, allow_unicode=True, width=200)

    print(f"Wrote {output_path}")
    print(f"Candidates: {sum(by_tier.values())} ({by_tier})")
    print(f"Dropped low-score: {manifest['meta']['dropped']}")
    print(f"Total pages in tier 1-3: {total_pages:,}")


if __name__ == "__main__":
    main()
