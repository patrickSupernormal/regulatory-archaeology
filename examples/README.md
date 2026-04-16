# Examples

This directory contains an input/output pair for the Privacy Act 1988 (Cth) extraction, demonstrating what the toolkit produces.

## Files

```
examples/
  sources/
    privacy_act_1988.md        # Input: converted markdown of the statute
  extractions/
    privacy_act_1988.json      # Output: structured AI-governance extraction
```

**Source** (`sources/privacy_act_1988.md`): The full text of the Privacy Act 1988 (Compilation No. 103, 10 June 2025), converted from the DOCX published on [legislation.gov.au](https://www.legislation.gov.au/C2004A03712/latest) to markdown via pandoc.

**Extraction** (`extractions/privacy_act_1988.json`): A structured extraction of AI-governance-relevant provisions, produced by running the prompt at `prompts/extract_provisions.md` (v0.1) against the source markdown using Claude Opus 4.6.

## Licence

Commonwealth of Australia legislation is published under [Creative Commons Attribution 4.0 International (CC-BY-4.0)](https://www.legislation.gov.au/copyright). The source markdown is a format conversion of that published text.

The structured extraction JSON is a derivative work and follows the same CC-BY-4.0 licence.

## Reproducibility

This extraction was produced with:

- **Prompt:** `prompts/extract_provisions.md` v0.1
- **Schema:** `prompts/schemas/extraction.schema.json`
- **Model:** Claude Opus 4.6
- **Date:** 2026-04-15
- **Source:** [Privacy Act 1988, Compilation 103](https://www.legislation.gov.au/C2004A03712/latest)

To reproduce, follow the workflow guide at `docs/guides/claude-code-workflow.md`.

## Citation

If you use this example in research or policy work, please cite via the repository's `CITATION.cff` file. The original statute should be cited as:

> Privacy Act 1988 (Cth), Compilation No. 103 (10 June 2025).
> Available at: https://www.legislation.gov.au/C2004A03712/latest
