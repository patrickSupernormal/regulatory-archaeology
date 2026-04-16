"""UK Legislation adapter stub (example only, does not run).

This is a commented reference implementation showing what a
``LegislationSource`` adapter looks like for legislation.gov.uk.
It exists to give contributors a concrete starting point, not to
provide a working UK scraper. If you want to build the real thing,
start here, read the API docs at https://www.legislation.gov.uk/developer,
and open a GitHub issue before you start writing code.

Key UK-specific patterns documented here:

1. Content negotiation via URI suffix:
   Append ``/data.xml`` to any legislation.gov.uk URL to get the
   machine-readable XML version. For example:
     https://www.legislation.gov.uk/ukpga/2018/12/contents
   becomes:
     https://www.legislation.gov.uk/ukpga/2018/12/contents/data.xml

2. SPARQL endpoint:
   legislation.gov.uk exposes a SPARQL endpoint at:
     https://www.legislation.gov.uk/sparql
   This is useful for enumeration queries ("list all UK Public
   General Acts in force") without paginating REST responses.

3. URI resolution:
   UK legislation uses hierarchical URIs that encode the act type,
   year, and chapter number:
     /ukpga/2018/12  =  UK Public General Acts, 2018, chapter 12
                        (the Data Protection Act 2018)
   Act types include ukpga (public general), uksi (statutory
   instruments), asp (acts of Scottish Parliament), and others.
   The full taxonomy is at https://www.legislation.gov.uk/developer/uris

4. Config YAML:
   A real adapter would read from config/jurisdictions/uk.yaml,
   following the same shape as config/jurisdictions/au_federal.yaml.
   The config would contain the base URL, SPARQL endpoint, act type
   filters, and any crawl-delay settings.

See also: docs/guides/jurisdiction-adaptation.md
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

# NOTE: These imports reference the real project modules but this file
# is not meant to be executed. They show what a working adapter would
# need to import.
#
# from tools.sources.base import ActMetadata, LegislationSource


class UKLegislationSource:  # would inherit from LegislationSource
    """UK legislation.gov.uk adapter (stub).

    A real implementation would subclass ``LegislationSource`` and read
    config from ``config/jurisdictions/uk.yaml``.

    API docs: https://www.legislation.gov.uk/developer
    SPARQL endpoint: https://www.legislation.gov.uk/sparql
    """

    # TODO: Accept config_path: Path | None = None and load uk.yaml
    def __init__(self) -> None:
        # TODO: Load config/jurisdictions/uk.yaml
        # self._config = _load_config(config_path)
        # self._base_url = self._config["base_url"]
        # self._sparql_endpoint = self._config["sparql_endpoint"]
        pass

    def list_acts(self) -> Iterator:  # -> Iterator[ActMetadata]
        """Enumerate UK legislation.

        Two approaches worth exploring:

        Option A: SPARQL query against https://www.legislation.gov.uk/sparql
          - Good for bulk enumeration ("all ukpga acts in force")
          - Returns structured metadata including title, year, status
          - Example query:
              SELECT ?uri ?title WHERE {
                ?uri a <http://www.legislation.gov.uk/def/legislation/UnitedKingdomPublicGeneralAct> ;
                     <http://purl.org/dc/terms/title> ?title .
              }

        Option B: REST pagination through /ukpga?page=1, /ukpga?page=2, etc.
          - Simpler but slower for large result sets
          - Content-negotiate with Accept: application/xml header
          - Or append /data.xml to the URL

        Either way, yield ActMetadata for each matching act.
        """
        # TODO: Implement enumeration via SPARQL or REST pagination
        # TODO: Filter to in-force acts only (check status field in metadata)
        # TODO: Handle pagination (SPARQL OFFSET/LIMIT or REST page params)
        raise NotImplementedError("UK adapter not yet implemented")

    def download(self, act_id: str, output_dir: Path) -> Path:
        """Download XML or HTML for a UK act.

        The content-negotiation trick: append /data.xml to any
        legislation.gov.uk URL to get machine-readable XML.

        For example, the Data Protection Act 2018:
          https://www.legislation.gov.uk/ukpga/2018/12/data.xml

        The downloaded XML uses the CLML schema (Crown Legislation
        Markup Language). You will need to convert this to markdown
        for the extraction pipeline, similar to how the AU adapter
        converts DOCX via pandoc.
        """
        # TODO: Build URL from act_id using the URI scheme
        #   e.g. f"{self._base_url}/{act_id}/data.xml"
        # TODO: Download with http_download() from tools.lib.http
        # TODO: Convert CLML XML to markdown (or use /data.htm for HTML)
        # TODO: Handle multi-part acts (some UK acts have schedules as
        #       separate documents)
        raise NotImplementedError("UK adapter not yet implemented")

    def url_for_document(self, act_id: str) -> str:
        """Return the primary URL for a UK act's document.

        UK legislation URIs follow the pattern:
          https://www.legislation.gov.uk/{type}/{year}/{chapter}

        For example:
          https://www.legislation.gov.uk/ukpga/2018/12
          (Data Protection Act 2018)

        Append /data.xml for machine-readable XML.
        """
        # TODO: Build and return the canonical URL
        #   e.g. f"{self._base_url}/{act_id}"
        raise NotImplementedError("UK adapter not yet implemented")
