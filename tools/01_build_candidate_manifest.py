#!/usr/bin/env python3
"""Build a candidate act manifest via title-keyword search.

Queries a legislation registry to identify principal in-force acts whose
titles match AI / automated-decision-making keywords. Merges hits across
keyword tiers, filters noise (amendments, transitional acts), enriches
each candidate with document metadata, and writes a YAML manifest for
downstream pipeline steps.

This script is the first step in the regulatory-archaeology pipeline.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml  # type: ignore[import-untyped]

from tools.lib.odata import odata_get
from tools.sources.au_federal import AUFederalRegisterSource, _load_config


@dataclass
class Candidate:
    """A candidate act identified by title-keyword matching."""

    id: str
    name: str
    year: int
    tier: int
    matched_keywords: list[str] = field(default_factory=list)
    latest_version_start: str | None = None
    docx_url: str | None = None
    page_count: int | None = None
    size_bytes: int | None = None


def search_titles_by_keyword(
    api_base: str,
    base_filter: str,
    keyword: str,
    crawl_delay: float,
) -> list[dict]:
    """Return all acts matching a keyword in name, within the base filter."""
    escaped = keyword.replace("'", "''")
    filter_expr = f"{base_filter} and contains(name,'{escaped}')"
    result = odata_get(
        api_base,
        "Titles",
        {
            "$filter": filter_expr,
            "$select": "id,name,year,status",
            "$orderby": "name",
            "$top": "100",
        },
        crawl_delay=crawl_delay,
    )
    return result.get("value", [])


def merge_candidates(
    keyword_hits: dict[str, tuple[int, list[dict]]],
) -> dict[str, Candidate]:
    """Deduplicate across keywords. Highest-tier (lowest number) wins."""
    candidates: dict[str, Candidate] = {}
    for keyword, (tier, hits) in keyword_hits.items():
        for hit in hits:
            act_id = hit["id"]
            if act_id not in candidates:
                candidates[act_id] = Candidate(
                    id=act_id,
                    name=hit["name"],
                    year=hit.get("year", 0),
                    tier=tier,
                    matched_keywords=[keyword],
                )
            else:
                cand = candidates[act_id]
                cand.matched_keywords.append(keyword)
                if tier < cand.tier:
                    cand.tier = tier
    return candidates


def enrich_candidate(
    candidate: Candidate,
    source: AUFederalRegisterSource,
) -> None:
    """Attach latest version metadata and download URL from the source adapter."""
    try:
        # Use the source adapter's internal enrichment to get ActMetadata
        act_meta = source._enrich(candidate.id, candidate.name, candidate.year)
    except Exception as exc:  # noqa: BLE001
        print(f"  ! enrichment failed for {candidate.id}: {exc}")
        return

    if act_meta.urls:
        candidate.docx_url = act_meta.urls[0]
    candidate.page_count = act_meta.metadata.get("page_count")
    candidate.size_bytes = act_meta.metadata.get("size_bytes")
    candidate.latest_version_start = act_meta.metadata.get("latest_version_start")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build a candidate act manifest via title-keyword search.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./output"),
        help="Directory for output files (default: ./output/)",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=None,
        help=(
            "Path to jurisdiction config YAML "
            "(default: config/jurisdictions/au_federal.yaml)"
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    output_dir: Path = args.output_dir
    output_path = output_dir / "candidate_manifest.yaml"

    config = _load_config(args.config)
    source = AUFederalRegisterSource(args.config)

    api_base: str = config["api_base"]
    crawl_delay: float = config.get("crawl_delay", 2.0)
    base_filter: str = config["query_filter"]
    keyword_tiers: dict = config.get("title_keyword_tiers", {})
    exclude_ids: set[str] = set(config.get("exclude_ids", []))

    print(f"API: {api_base}")
    print(f"Crawl delay: {crawl_delay}s between requests")
    print()

    keyword_hits: dict[str, tuple[int, list[dict]]] = {}
    for tier_str, keywords in keyword_tiers.items():
        tier = int(tier_str)
        print(f"=== Tier {tier} keywords ({len(keywords)}) ===")
        for keyword in keywords:
            hits = search_titles_by_keyword(
                api_base, base_filter, keyword, crawl_delay,
            )
            print(f"  '{keyword}': {len(hits)} hits")
            keyword_hits[keyword] = (tier, hits)
        print()

    raw_candidates = merge_candidates(keyword_hits)
    print(f"Merged: {len(raw_candidates)} unique candidates across all tiers")

    # Filter out noise + explicit excludes using the source adapter's logic
    filtered: dict[str, Candidate] = {}
    for act_id, cand in raw_candidates.items():
        if act_id in exclude_ids:
            continue
        if source._is_noise(cand.name, act_id):
            continue
        filtered[act_id] = cand

    dropped = len(raw_candidates) - len(filtered)
    print(f"Filtered noise + exclusions: dropped {dropped}")
    print(f"Remaining candidates: {len(filtered)}")
    print()

    # Log what was dropped
    print("Dropped as noise:")
    for act_id, cand in raw_candidates.items():
        if act_id not in filtered:
            reason = "excluded" if act_id in exclude_ids else "amendment/transitional"
            print(f"  - [{reason}] {cand.name}")
    print()

    # Enrich each candidate with document metadata
    print("Enriching with version + document metadata...")
    ordered_cands = sorted(filtered.values(), key=lambda c: (c.tier, c.name))
    for i, cand in enumerate(ordered_cands, 1):
        print(f"  [{i}/{len(filtered)}] {cand.name}")
        enrich_candidate(cand, source)

    # Sort: tier asc, page count desc within tier, then name
    ordered = sorted(
        filtered.values(),
        key=lambda c: (c.tier, -(c.page_count or 0), c.name),
    )

    # Summary
    by_tier: dict[int, int] = {}
    total_pages = 0
    total_bytes = 0
    for cand in ordered:
        by_tier[cand.tier] = by_tier.get(cand.tier, 0) + 1
        total_pages += cand.page_count or 0
        total_bytes += cand.size_bytes or 0

    manifest = {
        "meta": {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "api_base": api_base,
            "total_candidates": len(ordered),
            "by_tier": by_tier,
            "total_pages": total_pages,
            "total_bytes": total_bytes,
            "keyword_strategy": keyword_tiers,
        },
        "candidates": [asdict(c) for c in ordered],
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(manifest, fh, sort_keys=False, allow_unicode=True, width=120)

    print()
    print(f"Wrote manifest: {output_path}")
    print(f"  Candidates: {len(ordered)}")
    print(f"  By tier: {by_tier}")
    print(f"  Total pages: {total_pages:,}")
    print(f"  Total MB: {total_bytes / (1024 * 1024):.1f}")


if __name__ == "__main__":
    main()
