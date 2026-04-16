#!/usr/bin/env python3
"""Download Word documents for every enriched act, convert to markdown,
and scan for AI / automated-decision keywords.

Reads the full corpus manifest produced by 02_fetch_full_corpus.py,
downloads each act's DOCX file(s), converts them to markdown, scans
the text for keyword matches, and writes a match manifest. Idempotent:
skips downloads and conversions if outputs already exist.

If converted markdown exceeds ~200k tokens, the text is auto-chunked
on chapter/part/section markers and a chunk manifest is written alongside
the chunk files.

This script is step 3 of the regulatory-archaeology pipeline.
"""

from __future__ import annotations

import argparse
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import yaml  # type: ignore[import-untyped]

from tools.lib.docx import convert_documents
from tools.lib.http import http_download
from tools.lib.keywords import load_keywords

# Approximate token-to-char ratio for English text. GPT/Claude tokenisers
# average ~4 chars per token. 200k tokens ~ 800k chars.
AUTO_CHUNK_CHAR_THRESHOLD = 800_000

# Regex patterns for splitting on chapter/part/section markers.
# These are common in AU legislation markdown output from pandoc.
CHUNK_SPLIT_PATTERN = re.compile(
    r"(?m)^(?=#{1,3}\s+(?:Chapter|Part|Division|Schedule)\s)",
)

CONTEXT_CHARS = 120
MAX_SNIPPETS_PER_KEYWORD = 3


@dataclass
class ScanResult:
    """Result of scanning a single act's text for keyword matches."""

    id: str
    name: str
    matched: bool = False
    total_matches: int = 0
    strong_matches: int = 0
    per_keyword: dict[str, int] = field(default_factory=dict)
    snippets: dict[str, list[str]] = field(default_factory=dict)
    page_count: int | None = None
    error: str | None = None


def scan_text(
    text: str,
    strong_keywords: list[str],
    medium_keywords: list[str],
) -> tuple[dict[str, int], dict[str, list[str]]]:
    """Grep all keywords; return per-keyword counts and sample snippets."""
    all_keywords = strong_keywords + medium_keywords
    counts: dict[str, int] = {}
    snippets: dict[str, list[str]] = {}
    lowered = text.lower()
    for kw in all_keywords:
        matches = list(re.finditer(kw, lowered, flags=re.IGNORECASE))
        if not matches:
            continue
        counts[kw] = len(matches)
        snips: list[str] = []
        for m in matches[:MAX_SNIPPETS_PER_KEYWORD]:
            start = max(0, m.start() - CONTEXT_CHARS // 2)
            end = min(len(text), m.end() + CONTEXT_CHARS // 2)
            snip = re.sub(r"\s+", " ", text[start:end]).strip()
            snips.append(snip)
        snippets[kw] = snips
    return counts, snippets


def auto_chunk(
    text: str,
    act_id: str,
    text_dir: Path,
) -> list[Path]:
    """Split large text into chunks on chapter/part/section markers.

    Writes individual chunk files and a chunk_manifest.yaml alongside
    them. Returns the list of chunk file paths.
    """
    parts = CHUNK_SPLIT_PATTERN.split(text)
    # Filter out empty parts
    parts = [p for p in parts if p.strip()]

    if len(parts) <= 1:
        # No good split points found; write as single chunk
        chunk_path = text_dir / f"{act_id}_chunk_000.md"
        chunk_path.write_text(text, encoding="utf-8")
        return [chunk_path]

    chunk_paths: list[Path] = []
    manifest_entries: list[dict] = []

    for i, part in enumerate(parts):
        chunk_path = text_dir / f"{act_id}_chunk_{i:03d}.md"
        chunk_path.write_text(part, encoding="utf-8")
        chunk_paths.append(chunk_path)

        # Extract first line as label
        first_line = part.strip().split("\n", 1)[0][:120]
        manifest_entries.append({
            "index": i,
            "file": chunk_path.name,
            "chars": len(part),
            "label": first_line,
        })

    # Write chunk manifest
    chunk_manifest = {
        "act_id": act_id,
        "total_chunks": len(chunk_paths),
        "total_chars": len(text),
        "chunks": manifest_entries,
    }
    manifest_path = text_dir / f"{act_id}_chunks.yaml"
    with manifest_path.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(chunk_manifest, fh, sort_keys=False, allow_unicode=True)

    return chunk_paths


def save_matches(
    results: dict[str, ScanResult],
    matches_path: Path,
    strong_keywords: list[str],
    medium_keywords: list[str],
) -> None:
    """Write the fulltext match manifest."""
    ordered = sorted(
        results.values(),
        key=lambda r: (-r.strong_matches, -r.total_matches, r.name),
    )
    matched = [r for r in ordered if r.matched]
    total_matches_all = sum(r.total_matches for r in matched)
    total_strong_all = sum(r.strong_matches for r in matched)

    manifest = {
        "meta": {
            "generated": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "total_scanned": len(ordered),
            "total_matched": len(matched),
            "total_matches": total_matches_all,
            "total_strong_matches": total_strong_all,
            "strong_keywords": strong_keywords,
            "medium_keywords": medium_keywords,
        },
        "matched_acts": [asdict(r) for r in matched],
        "unmatched_acts": [
            {"id": r.id, "name": r.name, "error": r.error}
            for r in ordered if not r.matched
        ],
    }
    matches_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = matches_path.with_suffix(".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        yaml.safe_dump(manifest, fh, sort_keys=False, allow_unicode=True, width=200)
    tmp.replace(matches_path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Download DOCX files, convert to markdown, and scan for keywords.",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("./output"),
        help="Directory for output files (default: ./output/)",
    )
    parser.add_argument(
        "--retry-failed",
        action="store_true",
        help=(
            "Retry acts that previously failed (download or convert errors). "
            "Cleans up zero-byte partial downloads and re-attempts."
        ),
    )
    return parser.parse_args()


def load_manifest(manifest_path: Path) -> list[dict]:
    """Load the full corpus manifest and return enriched acts."""
    if not manifest_path.exists():
        print(f"ERROR: {manifest_path} not found. Run 02_fetch_full_corpus.py first.")
        sys.exit(1)
    data = yaml.safe_load(manifest_path.read_text(encoding="utf-8"))
    if not data or "acts" not in data:
        print(f"ERROR: {manifest_path} is empty or malformed")
        sys.exit(1)
    return [a for a in data["acts"] if a.get("enriched") and a.get("docx_urls")]


def load_previous_matches(matches_path: Path) -> dict | None:
    """Load previous match results for retry mode."""
    if not matches_path.exists():
        return None
    return yaml.safe_load(matches_path.read_text(encoding="utf-8"))


def process_act(
    act_id: str,
    name: str,
    urls: list[str],
    page_count: int | None,
    downloads_dir: Path,
    text_dir: Path,
    strong_keywords: list[str],
    medium_keywords: list[str],
    *,
    force_reconvert: bool = False,
) -> ScanResult:
    """Download, convert, and scan a single act. Returns a ScanResult."""
    r = ScanResult(id=act_id, name=name, page_count=page_count)

    # Download
    docx_paths: list[Path] = []
    for j, url in enumerate(urls):
        fname = f"vol{j:02d}.docx" if len(urls) > 1 else "act.docx"
        dest = downloads_dir / act_id / fname
        ok, err = http_download(url, dest)
        if not ok:
            r.error = f"download: {err}"
            return r
        docx_paths.append(dest)

    # Convert
    md_path = text_dir / f"{act_id}.md"
    if force_reconvert and md_path.exists():
        md_path.unlink()
    ok, err = convert_documents(docx_paths, md_path)
    if not ok:
        r.error = f"convert: {err}"
        return r

    # Read converted text
    try:
        text = md_path.read_text(encoding="utf-8", errors="replace")
    except Exception as exc:  # noqa: BLE001
        r.error = f"read: {exc}"
        return r

    # Auto-chunk if large
    if len(text) > AUTO_CHUNK_CHAR_THRESHOLD:
        chunk_paths = auto_chunk(text, act_id, text_dir)
        print(f"    auto-chunked into {len(chunk_paths)} chunks")

    # Scan
    counts, snippets = scan_text(text, strong_keywords, medium_keywords)
    if counts:
        r.matched = True
        r.per_keyword = counts
        r.snippets = snippets
        r.total_matches = sum(counts.values())
        r.strong_matches = sum(counts.get(k, 0) for k in strong_keywords)

    return r


def main() -> None:
    args = parse_args()
    output_dir: Path = args.output_dir
    manifest_path = output_dir / "full_corpus_manifest.yaml"
    downloads_dir = output_dir / "downloads"
    text_dir = output_dir / "text"
    matches_path = output_dir / "fulltext_matches.yaml"

    # Load keywords from config
    keywords = load_keywords()
    strong_keywords = keywords.get("strong", [])
    medium_keywords = keywords.get("medium", [])

    print(f"Manifest in:    {manifest_path}")
    print(f"Downloads:      {downloads_dir}")
    print(f"Text:           {text_dir}")
    print(f"Matches out:    {matches_path}")
    print(f"Strong keywords: {len(strong_keywords)}")
    print(f"Medium keywords: {len(medium_keywords)}")
    print()

    acts = load_manifest(manifest_path)

    if args.retry_failed:
        # Retry mode: only process acts that had errors in previous run
        prev = load_previous_matches(matches_path)
        if prev is None:
            print("No previous match results found. Run without --retry-failed first.")
            sys.exit(1)

        unmatched = prev.get("unmatched_acts", [])
        error_ids = {
            u["id"] for u in unmatched
            if u.get("error") and (
                u["error"].startswith("download:")
                or u["error"].startswith("convert:")
            )
        }

        acts_by_id = {a["id"]: a for a in acts}
        retry_acts = [acts_by_id[aid] for aid in error_ids if aid in acts_by_id]
        print(f"Retry mode: {len(retry_acts)} acts with previous errors")
        print()

        # Clean up zero-byte partial downloads
        for a in retry_acts:
            act_dir = downloads_dir / a["id"]
            if act_dir.exists():
                for f in act_dir.iterdir():
                    if f.is_file() and f.stat().st_size == 0:
                        f.unlink()

        # Process retries
        new_results: dict[str, ScanResult] = {}
        for i, a in enumerate(retry_acts, 1):
            act_id = a["id"]
            name = a["name"]
            urls = a["docx_urls"]
            print(f"[RETRY {i:4d}/{len(retry_acts)}] {name[:70]}")

            r = process_act(
                act_id, name, urls, a.get("page_count"),
                downloads_dir, text_dir,
                strong_keywords, medium_keywords,
                force_reconvert=True,
            )
            new_results[act_id] = r

            if r.error:
                print(f"  ! {r.error}")
            elif r.matched:
                top_kw = max(r.per_keyword.items(), key=lambda kv: kv[1])
                print(
                    f"    MATCH: {len(r.per_keyword)} keywords, "
                    f"{r.total_matches} total ({r.strong_matches} strong); "
                    f"top: {top_kw[0]!r} x{top_kw[1]}"
                )
            else:
                print("    ok (no matches)")

        # Merge retry results into previous matches
        fixed_ids = set(new_results.keys())
        prev_matched = prev.get("matched_acts", [])
        prev_unmatched = [u for u in unmatched if u["id"] not in fixed_ids]

        new_matched = [asdict(r) for r in new_results.values() if r.matched]
        new_clean = [
            {"id": r.id, "name": r.name, "error": None}
            for r in new_results.values()
            if not r.matched and not r.error
        ]
        still_errored = [
            {"id": r.id, "name": r.name, "error": r.error}
            for r in new_results.values()
            if r.error
        ]

        all_matched = prev_matched + new_matched
        all_matched.sort(
            key=lambda r: (
                -r.get("strong_matches", 0),
                -r.get("total_matches", 0),
                r["name"],
            ),
        )
        all_unmatched = prev_unmatched + new_clean + still_errored

        prev["matched_acts"] = all_matched
        prev["unmatched_acts"] = all_unmatched
        prev["meta"]["total_matched"] = len(all_matched)
        prev["meta"]["total_matches"] = sum(
            r.get("total_matches", 0) for r in all_matched
        )
        prev["meta"]["total_strong_matches"] = sum(
            r.get("strong_matches", 0) for r in all_matched
        )
        prev["meta"]["generated"] = time.strftime("%Y-%m-%dT%H:%M:%S")

        tmp = matches_path.with_suffix(".tmp")
        with tmp.open("w", encoding="utf-8") as fh:
            yaml.safe_dump(prev, fh, sort_keys=False, allow_unicode=True, width=200)
        tmp.replace(matches_path)

        print()
        print("=" * 60)
        print(f"Retried:       {len(retry_acts)}")
        print(f"New matches:   {len(new_matched)}")
        print(f"Total matched: {len(all_matched)}")
        return

    # Normal mode: process all acts
    print(f"Enriched acts to process: {len(acts)}")
    print()

    results: dict[str, ScanResult] = {}
    checkpoint_interval = 50

    for i, a in enumerate(acts, 1):
        act_id = a["id"]
        name = a["name"]
        urls = a["docx_urls"]

        print(f"[{i:4d}/{len(acts)}] {name[:70]}")

        r = process_act(
            act_id, name, urls, a.get("page_count"),
            downloads_dir, text_dir,
            strong_keywords, medium_keywords,
        )
        results[act_id] = r

        if r.error:
            print(f"  ! {r.error}")
        elif r.matched:
            top_kw = max(r.per_keyword.items(), key=lambda kv: kv[1])
            print(
                f"    MATCH: {len(r.per_keyword)} keywords, "
                f"{r.total_matches} total ({r.strong_matches} strong); "
                f"top: {top_kw[0]!r} x{top_kw[1]}"
            )

        if i % checkpoint_interval == 0:
            save_matches(results, matches_path, strong_keywords, medium_keywords)
            print(f"    -- checkpoint saved at {i}")

    save_matches(results, matches_path, strong_keywords, medium_keywords)

    # Summary
    matched = [r for r in results.values() if r.matched]
    print()
    print("=" * 60)
    print(f"Acts scanned:        {len(results)}")
    print(f"Matched:             {len(matched)}")
    print(f"Total matches:       {sum(r.total_matches for r in matched):,}")
    print(f"Total strong:        {sum(r.strong_matches for r in matched):,}")
    print(f"Output:              {matches_path}")


if __name__ == "__main__":
    main()
