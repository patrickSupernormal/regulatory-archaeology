#!/usr/bin/env python3
"""Enumerate every in-force principal act and build a full corpus manifest.

Pulls the complete list of acts from the configured legislation source,
enriches each with latest document metadata (download URLs, page counts,
sizes), and writes a YAML manifest. The manifest is checkpointed every
50 records so runs can resume after interruption.

This script is step 2 of the regulatory-archaeology pipeline.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml  # type: ignore[import-untyped]

from tools.sources.au_federal import AUFederalRegisterSource

CHECKPOINT_INTERVAL = 50


@dataclass
class Act:
    """An act record in the full corpus manifest."""

    id: str
    name: str
    year: int
    latest_version_start: str | None = None
    latest_compilation: str | None = None
    docx_urls: list[str] = field(default_factory=list)
    page_count: int | None = None
    size_bytes: int | None = None
    enriched: bool = False
    error: str | None = None


def load_existing(output_path: Path) -> dict[str, Act]:
    """Load a previous run for resume."""
    if not output_path.exists():
        return {}
    data = yaml.safe_load(output_path.read_text(encoding="utf-8"))
    if not data or "acts" not in data:
        return {}
    result: dict[str, Act] = {}
    for row in data["acts"]:
        act = Act(
            id=row["id"],
            name=row["name"],
            year=row.get("year", 0),
            latest_version_start=row.get("latest_version_start"),
            latest_compilation=row.get("latest_compilation"),
            docx_urls=list(row.get("docx_urls") or []),
            page_count=row.get("page_count"),
            size_bytes=row.get("size_bytes"),
            enriched=row.get("enriched", False),
            error=row.get("error"),
        )
        result[act.id] = act
    return result


def save_manifest(acts: dict[str, Act], output_path: Path) -> None:
    """Write the manifest atomically. Called periodically for resume-ability."""
    ordered = sorted(acts.values(), key=lambda a: a.name)
    enriched_count = sum(1 for a in ordered if a.enriched)
    error_count = sum(1 for a in ordered if a.error)
    total_pages = sum(a.page_count or 0 for a in ordered)
    total_bytes = sum(a.size_bytes or 0 for a in ordered)

    manifest = {
        "meta": {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "total_acts": len(ordered),
            "enriched": enriched_count,
            "errors": error_count,
            "pending": len(ordered) - enriched_count - error_count,
            "total_pages": total_pages,
            "total_bytes": total_bytes,
        },
        "acts": [asdict(a) for a in ordered],
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = output_path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(manifest, fh, sort_keys=False, allow_unicode=True, width=120)
    tmp.replace(output_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Enumerate all in-force principal acts and build a full corpus manifest.",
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
    output_path = output_dir / "full_corpus_manifest.yaml"

    source = AUFederalRegisterSource(args.config)

    print(f"Output: {output_path}")
    print()

    acts = load_existing(output_path)
    if acts:
        enriched = sum(1 for a in acts.values() if a.enriched)
        print(f"Resume: loaded {len(acts)} acts from previous run ({enriched} enriched)")
    print()

    # List all acts from the source adapter
    print("Listing all in-force principal acts...")
    count = 0
    for act_meta in source.list_acts():
        count += 1
        if act_meta.id not in acts:
            acts[act_meta.id] = Act(
                id=act_meta.id,
                name=act_meta.title,
                year=act_meta.metadata.get("year", 0),
                latest_version_start=act_meta.metadata.get("latest_version_start"),
                latest_compilation=act_meta.metadata.get("compilation_number"),
                docx_urls=list(act_meta.urls),
                page_count=act_meta.metadata.get("page_count"),
                size_bytes=act_meta.metadata.get("size_bytes"),
                enriched=bool(act_meta.urls),
            )
        elif not acts[act_meta.id].enriched:
            # Update with fresh data from the source
            existing = acts[act_meta.id]
            existing.docx_urls = list(act_meta.urls)
            existing.page_count = act_meta.metadata.get("page_count")
            existing.size_bytes = act_meta.metadata.get("size_bytes")
            existing.latest_version_start = act_meta.metadata.get("latest_version_start")
            existing.latest_compilation = act_meta.metadata.get("compilation_number")
            existing.enriched = bool(act_meta.urls)

        if count % CHECKPOINT_INTERVAL == 0:
            save_manifest(acts, output_path)
            print(f"  -- checkpoint at {count} acts")

    print(f"Total: {count} acts")
    print()

    # Final save
    save_manifest(acts, output_path)

    # Summary
    enriched = sum(1 for a in acts.values() if a.enriched)
    errors = sum(1 for a in acts.values() if a.error)
    total_pages = sum(a.page_count or 0 for a in acts.values())
    total_bytes = sum(a.size_bytes or 0 for a in acts.values())

    print("=" * 60)
    print(f"Total acts:   {len(acts)}")
    print(f"Enriched:     {enriched}")
    print(f"Errors:       {errors}")
    print(f"Total pages:  {total_pages:,}")
    print(f"Total DOCX:   {total_bytes / (1024 * 1024):.1f} MB")
    print(f"Output:       {output_path}")


if __name__ == "__main__":
    main()
