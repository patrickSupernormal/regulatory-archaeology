# Adapting the Toolkit to Other Jurisdictions

This toolkit ships with one working adapter: Australian Federal legislation via the OData v4 API at `api.prod.legislation.gov.au`. Every other jurisdiction is documented but not implemented. This guide covers everything you need to add one.

## The abstraction seam

The entire adapter layer sits behind a single abstract base class: `LegislationSource` in `tools/sources/base.py`. Implement three methods (`list_acts()`, `download()`, `url_for_document()`), write a YAML config file at `config/jurisdictions/<your_jurisdiction>.yaml`, and the rest of the pipeline works unchanged. The ABC is intentionally document-generic, not OData-generic. Your jurisdiction might use REST, SPARQL, bulk XML, or something else entirely. The pipeline does not care how you get the data, only that you return `ActMetadata` objects from `list_acts()` and a file path from `download()`.

The `ActMetadata` dataclass carries six fields: `id`, `title`, `status`, `urls`, `volumes`, and `metadata`. The first three are self-explanatory. `urls` is a list of download URLs (multi-volume acts have multiple entries, ordered by volume). `volumes` is an integer count. `metadata` is a dict for jurisdiction-specific fields the pipeline might need downstream (year, page count, compilation number, whatever your source provides). The pipeline reads known keys from `metadata` when it needs them but never couples to any specific source's field names.

Look at `tools/sources/au_federal.py` and `config/jurisdictions/au_federal.yaml` together. The Python code contains zero hardcoded URLs. Every endpoint, filter expression, URL template, and exclusion list lives in the YAML. This separation is intentional and your adapter should follow it. When someone reads your adapter six months from now, they should be able to understand what it does by reading the YAML config alone.

## Jurisdiction reference table

| Jurisdiction | Base URL | API Type | Auth | Rate Limits | Docs Link | Notes |
|---|---|---|---|---|---|---|
| AU Federal | `api.prod.legislation.gov.au/v1` | OData v4 | None | Undocumented | [API](https://api.prod.legislation.gov.au/v1) | Shipped. Reference implementation at `tools/sources/au_federal.py` |
| UK | `www.legislation.gov.uk` | REST + SPARQL | None | Undocumented | [Developer docs](https://www.legislation.gov.uk/developer) | Stub shipped at `tools/sources/_examples/uk_legislation_stub.py`. Content negotiation via `/data.xml` suffix |
| NZ | `api.legislation.govt.nz` | REST | **API key required** | Unknown | [Developer API](https://www.legislation.govt.nz/learn-more/legislation-data/developer-api/) | Email `contact@pco.govt.nz` to request an API key. See [API key convention](#api-key-convention) below |
| Canada | `github.com/justicecanada/laws-lois-xml` | Bulk XML | None | N/A | [GitHub repo](https://github.com/justicecanada/laws-lois-xml) | No API. Clone the repo and parse XML locally. Bilingual (English and French in separate dirs) |
| EU | `eur-lex.europa.eu` | SPARQL + REST | None | Undocumented | [Data reuse](https://eur-lex.europa.eu/content/help/data-reuse/reuse-contents-eurlex-details.html) | CELLAR SPARQL endpoint for structured queries. REST for individual documents. Multi-language |
| NSW Caselaw | N/A | None | N/A | N/A | [AustLII](http://www.austlii.edu.au/) | No API. Practical path is scraping AustLII. `robots.txt` compliance and terms-of-use are your responsibility. We do not ship a scraper |

**NZ is the important asymmetry here.** Every other jurisdiction in this table has either an open API or a public data dump. NZ requires an API key that you get by emailing a government address. Plan for a multi-day wait before you can test anything.

**Canada is a different kind of challenge.** There is no API at all. The Justice Canada team publishes the full consolidated statute corpus as XML files in a GitHub repository. Your adapter would clone or pull that repo and parse XML locally rather than making HTTP requests. This changes the shape of `list_acts()` significantly: instead of paginating an API, you are walking a directory tree. `download()` becomes a local file copy rather than a network fetch. It is still a `LegislationSource`, but the implementation looks very different from AU or UK.

**NSW caselaw has no programmatic access path we can ship.** The practical approach is scraping AustLII (the Australasian Legal Information Institute), which aggregates caselaw from multiple Australian jurisdictions. We do not ship a scraper because `robots.txt` compliance, terms of use, and rate-limiting are entirely your responsibility. If you build one, treat it as a personal research tool, not a community contribution to this repo.

## UK worked stub walkthrough

The file `tools/sources/_examples/uk_legislation_stub.py` shows what a `LegislationSource` adapter looks like for legislation.gov.uk. It does not run. It does not import real dependencies. It exists so you can see the shape of an adapter without reading the full AU Federal implementation.

The key UK-specific pattern is content negotiation. legislation.gov.uk serves HTML by default, but append `/data.xml` to any URL and you get machine-readable XML in the Crown Legislation Markup Language (CLML). So `https://www.legislation.gov.uk/ukpga/2018/12/contents` becomes `https://www.legislation.gov.uk/ukpga/2018/12/contents/data.xml`. This is the simplest way to get structured data out of the UK system. The alternative is the SPARQL endpoint at `https://www.legislation.gov.uk/sparql`, which is better for bulk enumeration queries (give me every UK Public General Act in force) but requires you to write SPARQL. The stub documents both approaches. UK legislation URIs encode the act type, year, and chapter number in the path: `/ukpga/2018/12` is UK Public General Acts, 2018, chapter 12 (the Data Protection Act 2018). The full URI taxonomy is documented at [legislation.gov.uk/developer/uris](https://www.legislation.gov.uk/developer/uris).

## Keyword tier adaptation

The keyword patterns in `config/keywords/ai_governance.yaml` are jurisdiction-neutral. They match English-language AI and automated-decision-making terminology that appears across AU, UK, NZ, CA, and EU legislation. Terms like "automated decision-making", "artificial intelligence", "algorithmic assessment" work in any English-language legislative corpus.

If your jurisdiction uses different terminology, or if you want to add jurisdiction-specific terms that would generate too much noise globally, create a jurisdiction-specific keyword file alongside the base one:

```
config/keywords/ai_governance.yaml        # base (jurisdiction-neutral)
config/keywords/ai_governance.uk.yaml     # UK-specific additions
config/keywords/ai_governance.nz.yaml     # NZ-specific additions
```

The pipeline loads the base keyword file by default. Jurisdiction-specific files are additive. There is no inheritance or override mechanism; the jurisdiction file just adds more patterns to the tiers. If a term appears in both files, it matches once (the pipeline deduplicates).

When would you need a jurisdiction-specific file? The UK uses "automated decision-making" in GDPR-derived legislation, which the base keywords already cover. But the EU AI Act introduces terms like "high-risk AI system", "general-purpose AI model", and "foundation model" that are EU-specific regulatory vocabulary. Similarly, if you were scanning Canadian legislation you might want to add French-language patterns ("intelligence artificielle", "prise de decision automatisee") for the bilingual corpus. These belong in jurisdiction-specific keyword files, not the base set.

## Contribution path

PRs for new `LegislationSource` implementations are welcome. The process:

1. **Open an issue first** describing which jurisdiction you want to add, what API you plan to use, and any authentication requirements. This avoids duplicate work and lets us flag known gotchas before you start writing code.
2. **Use the UK stub as your template.** Copy `tools/sources/_examples/uk_legislation_stub.py` to `tools/sources/<your_jurisdiction>.py` and fill in the method bodies. Subclass `LegislationSource` from `tools/sources/base.py`.
3. **Add a config YAML** at `config/jurisdictions/<your_jurisdiction>.yaml` following the shape of `config/jurisdictions/au_federal.yaml`. Keep all jurisdiction-specific constants (URLs, filters, exclusions) in the YAML, not in Python code.
4. **Add tests** if the jurisdiction's API supports it. At minimum, a smoke test that verifies config loading and URL construction.
5. **Update this guide.** Add your jurisdiction to the reference table above and document any quirks in the notes column.

See [CONTRIBUTING.md](../../CONTRIBUTING.md) for general contribution guidelines, code style, and pre-commit setup.

## API key convention

Jurisdictions that require authentication should read credentials from the environment variable `REGARCH_<JURISDICTION>_API_KEY`. For example:

- New Zealand: `REGARCH_NZ_API_KEY`
- A hypothetical Singapore adapter: `REGARCH_SG_API_KEY`

This convention is documented in the `LegislationSource` base class docstring at `tools/sources/base.py`. No shipped adapter currently requires an API key (AU Federal is open), but community adapters should follow this pattern. The toolkit never stores API keys in config files or source code.

Your adapter should check for the environment variable at initialization and raise a clear error if it is missing. Something like:

```python
import os

api_key = os.environ.get("REGARCH_NZ_API_KEY")
if not api_key:
    raise RuntimeError(
        "NZ legislation API requires an API key. "
        "Set REGARCH_NZ_API_KEY in your environment. "
        "Request a key at contact@pco.govt.nz"
    )
```

This fails fast with actionable guidance rather than silently returning empty results or crashing mid-pipeline with an opaque HTTP 401.

## See also

- [openstates/openstates-scrapers](https://github.com/openstates/openstates-scrapers) for prior art on multi-jurisdiction legislative data scraping. Different domain (US state legislatures) but the per-jurisdiction adapter pattern is similar.
- The `LegislationSource` ABC and `ActMetadata` dataclass in `tools/sources/base.py` for the full interface specification.
- The AU Federal reference implementation at `tools/sources/au_federal.py` for a working example of how config loading, pagination, URL construction, and download work in practice.
- The AU Federal config at `config/jurisdictions/au_federal.yaml` for the config file shape.
