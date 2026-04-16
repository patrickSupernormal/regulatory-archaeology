"""Legislation source adapters.

Each jurisdiction gets its own adapter module that implements the
``LegislationSource`` abstract base class defined in ``base.py``.
The adapter encapsulates all jurisdiction-specific API details,
URL patterns, and data-shape quirks.

Shipped adapters:
    - ``au_federal`` -- Australian Federal Register of Legislation

To add a new jurisdiction, see the adaptation guide in
``docs/guides/jurisdiction-adaptation.md`` (task 8).
"""

from tools.sources.base import ActMetadata, LegislationSource

__all__ = ["ActMetadata", "LegislationSource"]
