# Roadmap

Public milestones for the regulatory-archaeology toolkit. Dates are best-effort, not commitments. This is a solo-maintained project; timelines shift based on contributor interest and real-world feedback.

## v0.1.0 (April 2026) -- current

Australian Federal Register pipeline, extraction prompt, and Privacy Act worked example.

- Four-step pipeline: candidate discovery, corpus fetch with checkpointing, download/convert/auto-chunk, schema validation
- `LegislationSource` abstract base class with AU Federal reference implementation
- Extraction prompt v0.1 with structured-output JSON schema (including `_meta` provenance and framework alignment fields)
- Privacy Act 1988 source + extraction example pair
- Claude Code workflow guide and jurisdiction adaptation guide
- `doctor.py` preflight check
- Governance files: Apache 2.0 licence, CITATION.cff, CONTRIBUTING.md, SECURITY.md, pre-commit hooks (ruff + gitleaks)

## v0.2 (Q3 2026)

UK legislation adapter and extraction improvements.

- UK `LegislationSource` adapter (legislation.gov.uk REST + content negotiation)
- Improved chunking for large statutes (context-preserving splits for the extraction step, not just the download step)
- Additional extraction examples beyond the Privacy Act
- Prompt iteration based on recall analysis of v0.1 extractions
- Keyword tier refinements based on UK legislative vocabulary

## v0.3 (TBD)

Community jurisdiction adapters and broader reach.

- Community-contributed adapters (NZ, Canada, EU as candidates)
- Prompt iteration based on multi-jurisdiction feedback
- Cross-jurisdiction comparison tooling (structured diffs between extraction JSONs)
- Possible PyPI publication if the interface stabilises
