"""Abstract base class for legislation source adapters.

A ``LegislationSource`` encapsulates the API client, URL conventions,
and data-shape quirks of a single legislation registry. Concrete
implementations live in sibling modules (e.g. ``au_federal.py``).

The interface is intentionally document-generic, not OData-generic.
Different jurisdictions expose legislation through wildly different
APIs (OData, REST, SPARQL, bulk XML dumps). The ABC defines what
the pipeline needs from any source, not how a particular API works.

Adding a new source
-------------------
1. Create ``tools/sources/<jurisdiction>.py``.
2. Subclass ``LegislationSource`` and implement the three abstract
   methods: ``list_acts()``, ``download()``, ``url_for_document()``.
3. Add a config YAML at ``config/jurisdictions/<jurisdiction>.yaml``
   with API endpoints, filters, and any jurisdiction-specific constants.

See ``docs/guides/jurisdiction-adaptation.md`` for the full walkthrough.

API key convention
------------------
Jurisdictions that require authentication should read credentials from
the environment variable ``REGARCH_<JURISDICTION>_API_KEY``. For example,
New Zealand's legislation API would use ``REGARCH_NZ_API_KEY``. This
pattern is documented but not enforced in v0.1 (no shipped adapter
needs an API key). Community adapters should follow it.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class ActMetadata:
    """Metadata for a single piece of legislation.

    This dataclass carries the information the pipeline needs to
    identify, filter, and download legislation documents. Fields
    are jurisdiction-neutral; jurisdiction-specific details belong
    in the adapter implementation, not here.

    Attributes:
        id: Unique identifier within the source registry
            (e.g. ``C2004A03712`` for AU Federal).
        title: Full title of the act (e.g. ``Privacy Act 1988``).
        status: Current status string (e.g. ``in_force``, ``repealed``).
        urls: Download URLs for the act's documents. Multi-volume acts
            have multiple URLs ordered by volume number.
        volumes: Number of document volumes. Single-volume acts have
            ``volumes=1``; multi-volume acts (e.g. Corporations Act)
            have higher values.
        metadata: Arbitrary key-value pairs for jurisdiction-specific
            fields that the pipeline may need downstream (e.g. year,
            page_count, size_bytes, compilation_number). Adapters
            populate this dict; the pipeline reads known keys when
            needed without coupling to any specific source.
    """

    id: str
    title: str
    status: str = "unknown"
    urls: list[str] = field(default_factory=list)
    volumes: int = 1
    metadata: dict = field(default_factory=dict)


class LegislationSource(ABC):
    """Abstract base class for legislation source adapters.

    Subclasses encapsulate all details of a specific legislation
    registry: API protocol, authentication, URL templates, pagination,
    and data-shape quirks. The pipeline interacts with sources only
    through this interface.

    To add a new source, see ``docs/guides/jurisdiction-adaptation.md``.
    """

    @abstractmethod
    def list_acts(self) -> Iterator[ActMetadata]:
        """Enumerate available legislation from this source.

        Yields ``ActMetadata`` for each act that matches the source's
        configured filters (e.g. in-force principal acts only). The
        iterator handles pagination internally; callers simply iterate.

        Yields:
            ActMetadata for each matching act.
        """

    @abstractmethod
    def download(self, act_id: str, output_dir: Path) -> Path:
        """Download the document(s) for a single act.

        For multi-volume acts, all volumes are downloaded and combined
        into a single output file. The returned path points to the
        final combined document.

        Args:
            act_id: The act's unique identifier within this source.
            output_dir: Directory to write the downloaded file(s) into.

        Returns:
            Path to the downloaded (or combined) document file.

        Raises:
            FileNotFoundError: If the act_id is not found in this source.
            tools.lib.http.DownloadError: On network or HTTP errors.
        """

    @abstractmethod
    def url_for_document(self, act_id: str) -> str:
        """Get the primary download URL for an act's document.

        For multi-volume acts, returns the URL for volume 1 (or the
        single-volume URL if applicable).

        Args:
            act_id: The act's unique identifier within this source.

        Returns:
            The download URL as a string.
        """
