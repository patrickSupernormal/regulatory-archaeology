"""Australian Federal Register of Legislation source adapter.

Implements ``LegislationSource`` for the AU Federal Register OData v4
API. All AU-specific constants (API base URL, OData filter expressions,
URL templates, exclude lists) are read from the configuration file at
``config/jurisdictions/au_federal.yaml``. The Python code in this module
contains no hardcoded endpoint URLs.

AU-specific quirks handled here:
    - OData fields: ``titleId``, ``compilationNumber``, ``volumeNumber``,
      ``versionType`` are AU-specific and never leak into ``base.py``.
    - Multi-volume URL fix: the public download URL uses the pattern
      ``/text/original/word/{volume}`` (not ``/text/{volume}/word``).
      This is an AU-specific convention encapsulated in ``_build_urls()``.
    - Noise filtering: amendment, transitional, and consequential acts
      are dropped based on title-substring patterns, with an allowlist
      for known principal acts that happen to match noise patterns.

To add a new jurisdiction, see ``docs/guides/jurisdiction-adaptation.md``.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import yaml  # type: ignore[import-untyped]

from tools.lib.http import http_download
from tools.lib.odata import odata_get
from tools.sources.base import ActMetadata, LegislationSource

# Default config path relative to the repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent
_DEFAULT_CONFIG = _REPO_ROOT / "config" / "jurisdictions" / "au_federal.yaml"


def _load_config(config_path: Path | None = None) -> dict:
    """Load and return the AU Federal jurisdiction config."""
    path = config_path or _DEFAULT_CONFIG
    if not path.exists():
        raise FileNotFoundError(f"AU Federal config not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Expected a YAML dict in {path}")
    return data


class AUFederalRegisterSource(LegislationSource):
    """Australian Federal Register of Legislation adapter.

    Reads all configuration from ``config/jurisdictions/au_federal.yaml``.
    Uses the shared ``odata_get()`` helper for API calls and
    ``http_download()`` for fetching document files.
    """

    def __init__(self, config_path: Path | None = None) -> None:
        self._config = _load_config(config_path)
        self._api_base: str = self._config["api_base"]
        self._crawl_delay: float = self._config.get("crawl_delay", 2.0)
        self._query_filter: str = self._config["query_filter"]
        self._url_template: str = self._config["url_template"]
        self._page_size: int = self._config.get("page_size", 100)
        self._exclude_ids: set[str] = set(self._config.get("exclude_ids", []))
        self._principal_allowlist: set[str] = set(
            self._config.get("principal_allowlist", [])
        )
        self._noise_patterns: list[str] = self._config.get("noise_patterns", [])

        # Cache of act metadata keyed by act ID, populated by list_acts()
        # or by _lookup_act() for individual lookups.
        self._act_cache: dict[str, ActMetadata] = {}

    def list_acts(self) -> Iterator[ActMetadata]:
        """Enumerate all in-force principal Commonwealth acts.

        Paginates through the OData API, builds download URLs for each
        act's latest primary Word documents, and yields ActMetadata.
        Skips excluded IDs and noise-pattern matches (unless allowlisted).
        """
        rows = self._paginate_titles()
        for row in rows:
            act_id = row["id"]
            if act_id in self._exclude_ids:
                continue
            title = row.get("name", "")
            if self._is_noise(title, act_id):
                continue

            # Enrich with document metadata
            act_meta = self._enrich(act_id, title, row.get("year", 0))
            self._act_cache[act_id] = act_meta
            yield act_meta

    def download(self, act_id: str, output_dir: Path) -> Path:
        """Download Word document(s) for a single act.

        Multi-volume acts produce multiple .docx files named by volume
        number. Returns the path to the first (or only) downloaded file.

        Args:
            act_id: AU legislation register ID (e.g. ``C2004A03712``).
            output_dir: Directory to write files into.

        Returns:
            Path to the downloaded .docx file (first volume for
            multi-volume acts).
        """
        act = self._lookup_act(act_id)
        if not act.urls:
            raise FileNotFoundError(
                f"No download URLs for act {act_id} ({act.title})"
            )

        output_dir.mkdir(parents=True, exist_ok=True)
        first_path: Path | None = None

        for i, url in enumerate(act.urls):
            fname = f"vol{i:02d}.docx" if act.volumes > 1 else "act.docx"
            dest = output_dir / act_id / fname
            ok, err = http_download(
                url,
                dest,
                crawl_delay=self._crawl_delay,
            )
            if not ok:
                raise FileNotFoundError(
                    f"Download failed for {act_id} vol {i}: {err}"
                )
            if first_path is None:
                first_path = dest

        assert first_path is not None
        return first_path

    def url_for_document(self, act_id: str) -> str:
        """Return the primary download URL for an act.

        For multi-volume acts, returns the first volume's URL.
        """
        act = self._lookup_act(act_id)
        if not act.urls:
            raise FileNotFoundError(
                f"No download URLs for act {act_id} ({act.title})"
            )
        return act.urls[0]

    # -- Internal helpers ------------------------------------------------

    def _paginate_titles(self) -> list[dict]:
        """Fetch all matching titles from the OData API, handling pagination."""
        base_params = {
            "$filter": self._query_filter,
            "$select": "id,name,year",
            "$orderby": "name",
            "$top": str(self._page_size),
        }
        all_rows: list[dict] = []
        skip = 0
        while True:
            params = dict(base_params)
            params["$skip"] = str(skip)
            result = odata_get(
                self._api_base,
                "Titles",
                params,
                crawl_delay=self._crawl_delay,
            )
            page = result.get("value", [])
            if not page:
                break
            all_rows.extend(page)
            if len(page) < self._page_size:
                break
            skip += self._page_size
        return all_rows

    def _enrich(self, act_id: str, title: str, year: int) -> ActMetadata:
        """Query document metadata and build ActMetadata for a single act."""
        try:
            docs_resp = odata_get(
                self._api_base,
                "Documents",
                {
                    "$filter": (
                        f"titleId eq '{act_id}' and type eq 'Primary' "
                        f"and format eq 'Word'"
                    ),
                    "$select": (
                        "start,format,pageCount,sizeInBytes,"
                        "volumeNumber,compilationNumber"
                    ),
                    "$orderby": "start desc",
                    "$top": "50",
                },
                crawl_delay=self._crawl_delay,
            )
        except Exception:
            return ActMetadata(
                id=act_id,
                title=title,
                status="in_force",
                metadata={"year": year},
            )

        values = docs_resp.get("value", [])
        if not values:
            return ActMetadata(
                id=act_id,
                title=title,
                status="in_force",
                metadata={"year": year},
            )

        # Pick the most recent compilation
        latest_start = values[0]["start"]
        latest_docs = [d for d in values if d["start"] == latest_start]
        latest_docs.sort(key=lambda d: d.get("volumeNumber", 0))

        urls = self._build_urls(act_id, latest_start, latest_docs)
        volumes = len(latest_docs)

        total_pages = sum(d.get("pageCount") or 0 for d in latest_docs)
        total_bytes = sum(d.get("sizeInBytes") or 0 for d in latest_docs)
        compilation = latest_docs[0].get("compilationNumber")

        return ActMetadata(
            id=act_id,
            title=title,
            status="in_force",
            urls=urls,
            volumes=volumes,
            metadata={
                "year": year,
                "page_count": total_pages or None,
                "size_bytes": total_bytes or None,
                "compilation_number": compilation,
                "latest_version_start": latest_start,
            },
        )

    def _build_urls(
        self,
        act_id: str,
        start: str,
        docs: list[dict],
    ) -> list[str]:
        """Assemble download URLs from the URL template.

        Handles the AU-specific multi-volume URL pattern:
        single-volume acts use segment="original", multi-volume acts
        use segment="original/word/{N}" via the template.

        The original scripts had a bug where multi-volume URLs used
        ``/text/{N}/word`` instead of ``/text/original/word/{N}``.
        This method produces the correct URLs.
        """
        effective = start[:10]  # YYYY-MM-DD from ISO timestamp
        urls: list[str] = []

        for doc in docs:
            vol = doc.get("volumeNumber", 0)
            if vol == 0:
                # Single-volume: /text/original/word
                segment = "original"
                url = self._url_template.format(
                    act_id=act_id,
                    effective=effective,
                    segment=segment,
                    format="word",
                )
            else:
                # Multi-volume: /text/original/word/{N}
                # The template produces /text/{segment}/{format} but for
                # multi-volume we need /text/original/{format}/{N}.
                # We use segment="original" and format="word/{vol}".
                url = self._url_template.format(
                    act_id=act_id,
                    effective=effective,
                    segment="original",
                    format=f"word/{vol}",
                )
            urls.append(url)

        return urls

    def _is_noise(self, title: str, act_id: str) -> bool:
        """Check whether an act title matches noise patterns."""
        if act_id in self._principal_allowlist:
            return False
        return any(pattern in title for pattern in self._noise_patterns)

    def _lookup_act(self, act_id: str) -> ActMetadata:
        """Look up act metadata from cache or fetch it."""
        if act_id in self._act_cache:
            return self._act_cache[act_id]
        # Fetch directly if not cached
        act = self._enrich(act_id, "", 0)
        self._act_cache[act_id] = act
        return act
