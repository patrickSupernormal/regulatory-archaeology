# regulatory-archaeology

> Map the gap between AI capability and AI governance, jurisdiction by jurisdiction.

## What this is

This is a research methodology for systematically auditing a jurisdiction's statute corpus for AI-governance-relevant provisions. Not a product. Not a platform. A toolkit that turns the question "what does the law actually say about AI here?" into structured, comparable, citable data.

Most jurisdictions have no dedicated AI legislation. What they have is a patchwork of data protection, consumer safety, discrimination, and sector-specific rules that implicitly govern AI systems without naming them. This toolkit extracts that patchwork into structured JSON, provision by provision, so researchers and policy analysts can see what exists, what's missing, and where the structural gaps are.

## Quickstart

The fastest path to your first extraction result is the [Claude Code workflow guide](docs/guides/claude-code-workflow.md). But before you start, run the preflight check:

```bash
git clone https://github.com/patrickSupernormal/regulatory-archaeology.git
cd regulatory-archaeology
uv sync
python tools/doctor.py
```

`doctor.py` checks your Python version, pandoc installation, config files, and output directory. Fix anything it flags, then follow the workflow guide for the full extraction command.

The canonical extraction command looks like this:

```bash
claude -p \
  --bare \
  --no-session-persistence \
  --json-schema prompts/schemas/extraction.schema.json \
  --model opus \
  --max-turns 3 \
  < output/text/STATUTE_ID.md \
  > output/extractions/STATUTE_ID.json
```

See the [workflow guide](docs/guides/claude-code-workflow.md) for what each flag does and why it matters.

## Pipeline

The download-and-scan pipeline has four numbered steps. The extraction step (the part that produces the structured JSON) runs separately via Claude Code.

```mermaid
graph LR
    A["01: Build candidate manifest"] --> B["02: Fetch full corpus metadata"]
    B --> C["03: Download, convert, and scan"]
    C --> D["04: Reconcile and validate"]
```

| Step | Script | What it does |
|------|--------|-------------|
| 01 | `tools/01_build_candidate_manifest.py` | Queries the legislation API for acts matching keyword tiers |
| 02 | `tools/02_fetch_full_corpus.py` | Fetches full metadata for every candidate; checkpoints mid-run |
| 03 | `tools/03_download_and_scan.py` | Downloads DOCX, converts to markdown, auto-chunks large statutes |
| 04 | `tools/04_reconcile_candidates.py` | Validates extraction JSON against the schema; reconciles outputs |

After the pipeline produces markdown statute text, the extraction step uses Claude Code with a structured-output schema to produce per-statute JSON extractions. See the [workflow guide](docs/guides/claude-code-workflow.md) for details.

## Data provenance

**Source legislation.** Commonwealth of Australia legislation accessed via the [Federal Register of Legislation API](https://api.prod.legislation.gov.au/v1) is published under [CC-BY-4.0](https://www.legislation.gov.au/copyright) by the Australian Government.

**Extraction outputs.** The JSON extractions in `examples/extractions/` inherit the CC-BY-4.0 licence from their source material.

**Toolkit code.** The pipeline scripts, extraction prompt, schema, and all other code in this repository are licensed under Apache 2.0. See [LICENSE](LICENSE).

## What this method can and cannot do

This section matters more than the quickstart. If you skip it, you will overestimate what the toolkit tells you.

**Constraints:**

1. **No enforcement or case-law coverage.** The toolkit extracts provisions from statute text. It does not capture how those provisions have been interpreted, enforced, or limited by courts. A provision that looks strong on paper may be dead letter in practice. A provision that looks weak may have been stretched by judicial interpretation. The extraction is a starting point for analysis, not a substitute for it.

2. **LLM extraction has recall limits.** The model reads a statute and identifies provisions it judges AI-relevant. It will miss things. Absence of a provision in the extraction is not evidence that the provision does not exist or is not relevant. This is a recall problem inherent to single-pass LLM extraction, and it gets worse with longer statutes. See the worked failure example below.

3. **Delegated legislation is not covered by default.** The pipeline targets principal acts (statutes passed by parliament). Regulations, rules, standards, and codes made under delegated authority are a separate corpus. In many jurisdictions, the most specific AI-relevant rules live in delegated legislation (e.g., the Australian Privacy Principles are technically a Schedule to the Privacy Act, but sector-specific codes made under the Act add detail). The toolkit can be pointed at delegated legislation if the source API exposes it, but it does not do so by default.

4. **PDF-scan statutes are out of scope.** The pipeline converts DOCX to markdown. Statutes published only as scanned PDFs (common in older or smaller jurisdictions) cannot be processed without an OCR step that this toolkit does not include. If your jurisdiction publishes legislation as image PDFs, you need to solve the OCR problem before this toolkit can help.

5. **Keyword-tier bias toward English AI terminology.** The candidate discovery step uses English-language keyword tiers ("artificial intelligence", "automated decision", "algorithmic", etc.). This works for English-language legislative corpora. For bilingual jurisdictions (Canada, EU), you need to add keyword patterns in the other language. For non-English jurisdictions, the keyword approach needs a complete rethink. See the [jurisdiction adaptation guide](docs/guides/jurisdiction-adaptation.md) for how to extend the keyword tiers.

6. **Single-model, single-prompt extraction.** Each statute is extracted once, by one model, with one prompt. There is no ensemble, no cross-validation, no human-in-the-loop review built into the pipeline. The `_meta` block in each extraction records which model and prompt version produced it, so you can track provenance and re-extract when the prompt improves.

**Worked failure example:**

The Privacy Act extraction at [`examples/extractions/privacy_act_1988.json`](examples/extractions/privacy_act_1988.json) captures 16 provisions across the Act's operative text. But it misses **APP 12 (access to personal information)** entirely. APP 12 gives individuals the right to request access to personal information an entity holds about them. This is the closest Australian analogue to GDPR data subject access rights, and it is directly relevant to AI governance: could an individual use APP 12 to request access to AI-inferred data an organisation holds about them? The extraction also misses APP 9 (government-related identifiers) and APP 2 (anonymity and pseudonymity), both of which have AI-governance implications.

This is not a bug in the prompt or the schema. The schema has fields to capture these provisions (`category: "data-protection"`, `ai_relevance: "medium"`). The model simply did not flag them during its single pass through a 471-page statute. This is the recall problem described in constraint 2 above. For high-stakes analysis, treat the extraction as a starting index, not a complete inventory.

## What this is NOT

To prevent misuse and misunderstanding:

- **Not a comprehensive audit.** This toolkit produces a structured first pass. A comprehensive AI governance audit requires case-law research, regulatory guidance analysis, stakeholder consultation, and expert legal review. This is the statute-text layer only.
- **Not a substitute for legal advice.** The extractions are research artifacts, not legal opinions. Do not make compliance decisions based on them.
- **Not a case-law search tool.** Courts interpret statutes. This toolkit reads statutes. Those are different things.
- **Not an AI-regulation compliance checker.** It maps what exists in statute. It does not tell you whether your AI system complies.

## Privacy

This toolkit makes network requests only to the legislation API you configure. No telemetry, no analytics, no usage tracking. Ever.

The repository includes an [`ai.robots.txt`](ai.robots.txt) file requesting that AI training crawlers do not index this repository. The practical effect is uncertain (most crawlers ignore `robots.txt`), but the signal matters given the subject matter.

## Adapting to other jurisdictions

The toolkit ships with one working adapter: Australian Federal legislation. The `LegislationSource` abstract base class in `tools/sources/base.py` defines the interface for adding more. Implement three methods, write a YAML config, and the rest of the pipeline works unchanged.

| Jurisdiction | API type | Status |
|---|---|---|
| AU Federal | OData v4 | Shipped (reference implementation) |
| UK | REST + SPARQL | Stub shipped |
| NZ | REST (API key required) | Documented |
| Canada | Bulk XML | Documented |
| EU | SPARQL + REST | Documented |

See the [jurisdiction adaptation guide](docs/guides/jurisdiction-adaptation.md) for the full walkthrough, including the UK stub, keyword tier adaptation, and the API key convention.

## Reproducibility

The Privacy Act example at `examples/extractions/privacy_act_1988.json` was generated with Claude Opus 4.6 via Claude Code, April 2026, prompt v0.1. The `_meta` block in each extraction JSON records the model, prompt version, toolkit version, and extraction date so that results can be traced to a specific configuration.

## Citation, licence, and contributing

**Citing this work.** If you use this toolkit in research or policy work, please cite it. The canonical citation metadata is in [CITATION.cff](CITATION.cff). Here is the BibTeX:

```bibtex
@software{brosnan_regulatory_archaeology_2026,
  author       = {Brosnan, Patrick},
  title        = {regulatory-archaeology},
  year         = {2026},
  version      = {0.1.0},
  url          = {https://github.com/patrickSupernormal/regulatory-archaeology},
  license      = {Apache-2.0}
}
```

**Licence.** Toolkit code (pipeline scripts, prompts, schema) is [Apache 2.0](LICENSE). Example extractions in `examples/` are [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/), inherited from the source legislation. See [NOTICE](NOTICE) for details.

**Contributing.** PRs are welcome, especially jurisdiction adapters. Open an issue first to coordinate. See [CONTRIBUTING.md](CONTRIBUTING.md) for setup, code style, and pre-commit hooks.

**Security.** See [SECURITY.md](SECURITY.md).

**Transfer status.** Built by Patrick Brosnan. Intended for eventual transfer to a dedicated AI-safety research organisation.

**Acknowledgments.** Placeholder for collaborators when they arrive.
