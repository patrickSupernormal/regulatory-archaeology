---
name: extract_provisions
version: "0.1"
description: Extract AI-governance-relevant provisions from a statute into structured JSON
model: claude-opus-4-6
max_turns: 3
temperature: 0
inputs:
  - statute_markdown: full text of the statute in markdown format
outputs:
  - extraction_json: schema-valid JSON per extraction.schema.json
---

# Extract AI Governance Provisions

You are extracting AI-governance-relevant provisions from a statute. Your output is a single JSON object conforming to `schemas/extraction.schema.json`.

**Goal:** Read the full statute text, identify every provision relevant to AI governance (whether AI is named or not), and produce a structured extraction that maps the act's coverage, gaps, enforcement machinery, and international comparison points. Most statutes will have zero direct AI references. The value is in finding the implicit coverage and the structural gaps.

## Schema

Your output must conform to the JSON Schema at `schemas/extraction.schema.json`. Read it before you begin.

## What to extract

For each act, identify and structure:

1. **Direct AI references** -- any use of "artificial intelligence", "machine learning", "algorithm", "automated decision", "automated system", "AI", "neural network", "biometric", "facial recognition", "profiling" in the text. Most acts have zero.

2. **Indirect AI coverage** -- provisions that DO cover AI systems even when AI is not named. Example: data protection principles that govern AI training data handling implicitly. Employment protections that cover algorithmic management implicitly. These are the provisions that would be cited in a contested case.

3. **Definitions** relevant to AI governance -- "personal information", "sensitive information", "automated system", "biometric information", etc. Capture verbatim where possible.

4. **Cross-references** to other acts that create regulatory structure. Identify the web.

5. **Enforcement mechanisms** -- who enforces, what penalties, what remedies for affected individuals. Note applicability to AI-mediated harm.

6. **Gaps and ambiguities** -- places the text fails to address AI-specific concerns; places where amendment would clearly be required vs places where interpretation could stretch.

7. **International comparison hooks** -- where this act aligns with or diverges from EU AI Act, GDPR, Canada AIDA, OECD AI Principles.

## Style rules

- **Be specific.** Section numbers, not "somewhere in the act." Verbatim quotes for highly AI-relevant provisions, not paraphrases.
- **Be honest about absence.** If the act has zero direct AI references, say so plainly. Do not inflate relevance to justify inclusion.
- **Cross-references matter.** Regulatory frameworks are networks. An act that appears AI-adjacent becomes AI-governing when it is enforced through another act's machinery.
- **Note the compilation date.** Provisions can change; the extraction reflects a point-in-time reading.
- **Stretch vs. amend.** For each gap: could existing text be interpreted to cover the AI case, or would it need legislative amendment?

## Framework alignment fields

For each provision in the `provisions` array, populate the optional framework alignment fields when relevant:

- `eu_ai_act_alignment`: Map the provision to the most relevant EU AI Act article(s). State whether the provision is aligned, partially aligned, or leaves a gap. Example: "Partial alignment with Art 13 transparency obligations -- requires disclosure of collection purposes but not of automated processing logic."

- `oecd_principles_alignment`: Map the provision to the relevant OECD AI Principle(s). The five OECD principles are:
  1. Inclusive growth, sustainable development and well-being
  2. Human-centred values and fairness
  3. Transparency and explainability
  4. Robustness, security and safety
  5. Accountability

  Example: "Aligns with Principle 4 (Robustness, security and safety) -- mandates reasonable security measures for stored data."

Leave these fields absent (do not include them) when the provision has no meaningful connection to either framework.

## The _meta block

Every extraction must include a `_meta` object at the top level:

```json
"_meta": {
  "prompt_version": "0.1",
  "model": "claude-opus-4-6",
  "toolkit_version": "0.1.0",
  "extracted_at": "2026-04-16T14:00:00Z",
  "source_url": "https://www.legislation.gov.au/C2004A03712/latest/text"
}
```

- `prompt_version`: must match the `version` field in this prompt's frontmatter
- `model`: the model performing the extraction
- `toolkit_version`: the regulatory-archaeology release version
- `extracted_at`: ISO 8601 timestamp of when you performed the extraction
- `source_url`: the canonical URL for the legislation source

## Examples

### Example 1: A statute with no direct AI references but implicit coverage

Given a hypothetical "Data Handling Standards Act 2023" that establishes data quality obligations for government agencies:

```json
{
  "act_id": "SYNTHETIC-001",
  "act_name": "Data Handling Standards Act 2023",
  "compilation_date": "2024-01-15",
  "total_pages": 42,
  "extraction_date": "2026-04-16",
  "summary": "Establishes minimum data quality, retention, and access standards for Commonwealth agencies. Requires agencies to maintain accurate records, provide individuals with access to records held about them, and dispose of records according to approved schedules. Administered by the National Archives via the Records Authority framework.",
  "ai_governance_scope": {
    "directly_names_ai": false,
    "direct_ai_references": [],
    "covers_automated_decisions_implicitly": false,
    "covers_biometrics": false,
    "covers_profiling": false,
    "covers_data_for_ai_training": true,
    "assessment": "The act does not mention AI, machine learning, or automated systems. However, its data quality obligations (s 14-18) apply to any dataset held by a Commonwealth agency, including datasets used to train or validate AI models. The accuracy requirements in s 15 could be stretched to cover training data curation but were clearly drafted for traditional records management."
  },
  "provisions": [
    {
      "id": "p001",
      "section": "s 15",
      "title": "Accuracy of records",
      "category": "data-protection",
      "substantive_summary": "Agencies must take reasonable steps to ensure records are accurate, complete, and up to date before using them for any official purpose. Annual audit of record accuracy required for high-volume datasets.",
      "ai_relevance": "medium",
      "ai_relevance_note": "Applies to AI training datasets held by agencies. An agency training a model on inaccurate records would breach s 15. However, 'reasonable steps' is calibrated for traditional records, not statistical datasets where individual record accuracy matters less than distributional properties.",
      "cross_references": ["s 14", "s 22"],
      "eu_ai_act_alignment": "Partial alignment with Art 10 (data and data governance) -- both require data quality for intended use, but Art 10 specifically addresses training data while s 15 addresses records generally.",
      "oecd_principles_alignment": "Aligns with Principle 4 (Robustness, security and safety) -- data accuracy supports robust system outputs."
    }
  ],
  "definitions": [
    {
      "term": "record",
      "section": "s 4",
      "verbatim": "record means information in any form that is created, received, or maintained by an agency in the conduct of its affairs",
      "ai_relevance_note": "Broad definition. Training datasets, model outputs stored for audit, and inference logs all qualify as 'records' under this definition."
    }
  ],
  "cross_references_external": [
    {
      "to_act": "Archives Act 1983",
      "mechanism": "incorporates",
      "note": "Disposal schedules under the Archives Act govern retention of agency records including AI-related datasets."
    }
  ],
  "enforcement_mechanisms": [
    {
      "body": "National Archives of Australia",
      "mechanism": "investigation",
      "max_penalty": "No civil penalty; compliance reporting to Parliament",
      "applicability_to_ai": "low"
    }
  ],
  "gaps_and_ambiguities": [
    {
      "issue": "No concept of algorithmic outputs as records",
      "significance": "medium",
      "note": "The act governs records held by agencies but does not address whether AI-generated outputs (predictions, risk scores, recommendations) are 'records' that trigger quality and access obligations. Stretch interpretation is possible under the broad 'record' definition but has not been tested."
    }
  ],
  "international_comparison_hooks": [
    {
      "instrument": "EU AI Act Art 10 (data and data governance)",
      "alignment": "partial",
      "note": "Both require data quality. Art 10 is AI-specific and addresses training data bias; s 15 is general-purpose and addresses record accuracy."
    }
  ],
  "extraction_notes": "Synthetic example for illustration. Not a real statute.",
  "_meta": {
    "prompt_version": "0.1",
    "model": "claude-opus-4-6",
    "toolkit_version": "0.1.0",
    "extracted_at": "2026-04-16T10:00:00Z",
    "source_url": "https://example.gov.au/SYNTHETIC-001"
  }
}
```

### Example 2: A statute with a direct AI reference

Given a hypothetical "Online Safety Amendment Act 2024" that adds deepfake provisions:

```json
{
  "act_id": "SYNTHETIC-002",
  "act_name": "Online Safety Amendment Act 2024",
  "compilation_date": "2024-06-01",
  "total_pages": 18,
  "extraction_date": "2026-04-16",
  "summary": "Amends the Online Safety Act 2021 to add offences for non-consensual AI-generated intimate images. Creates a new Part 9A establishing a take-down regime administered by the eSafety Commissioner. Applies to content generated by artificial intelligence or machine learning systems.",
  "ai_governance_scope": {
    "directly_names_ai": true,
    "direct_ai_references": [
      {
        "section": "s 75A(1)",
        "term": "artificial intelligence",
        "verbatim": "intimate image generated in whole or in part by artificial intelligence or machine learning",
        "assessment": "Substantive. Defines the scope of new deepfake offences. AI is not incidental here; it is the regulatory target."
      }
    ],
    "covers_automated_decisions_implicitly": false,
    "covers_biometrics": true,
    "covers_profiling": false,
    "covers_data_for_ai_training": false,
    "assessment": "This act directly targets AI-generated content in a narrow domain (intimate images). It does not establish general AI governance, but it is one of the few statutes where 'artificial intelligence' appears in operative text with substantive regulatory consequences."
  },
  "provisions": [
    {
      "id": "p001",
      "section": "s 75A",
      "title": "Prohibition on non-consensual AI-generated intimate images",
      "category": "safety",
      "substantive_summary": "Creates a civil penalty for distributing intimate images of an identified or identifiable person that were generated in whole or in part by artificial intelligence or machine learning, without the depicted person's consent.",
      "ai_relevance": "high",
      "ai_relevance_note": "One of the few Australian provisions that directly names and regulates an AI output. Establishes that AI-generated content depicting real persons triggers legal consequences. Narrow scope (intimate images only) but demonstrates the legislative pattern for AI-specific regulation.",
      "verbatim_quote": "A person must not distribute an intimate image of another person if the image was generated in whole or in part by artificial intelligence or machine learning",
      "cross_references": ["s 75B", "s 75C"],
      "eu_ai_act_alignment": "Aligns with Art 52(3) transparency obligations for deepfakes -- both require disclosure/regulation of AI-generated content depicting real persons, though the EU provision is broader (covers all deepfakes, not just intimate images).",
      "oecd_principles_alignment": "Aligns with Principle 2 (Human-centred values and fairness) -- protects individuals from non-consensual AI-generated depictions."
    }
  ],
  "definitions": [
    {
      "term": "AI-generated intimate image",
      "section": "s 75A(3)",
      "verbatim": "an image that depicts or appears to depict an identified or identifiable person in an intimate pose or state of undress, where the image was created or altered using artificial intelligence, machine learning, or any other computational technique",
      "ai_relevance_note": "Broad technical scope -- 'any other computational technique' future-proofs beyond current AI terminology."
    }
  ],
  "cross_references_external": [
    {
      "to_act": "Online Safety Act 2021",
      "mechanism": "amends",
      "note": "Parent act. The eSafety Commissioner's existing enforcement powers extend to the new AI deepfake provisions."
    }
  ],
  "enforcement_mechanisms": [
    {
      "body": "eSafety Commissioner",
      "mechanism": "take-down notice + civil penalty",
      "max_penalty": "$500,000 for individuals; $2,500,000 for bodies corporate",
      "applicability_to_ai": "high"
    }
  ],
  "gaps_and_ambiguities": [
    {
      "issue": "No obligation on AI model providers to prevent generation",
      "significance": "high",
      "note": "The act targets distribution, not generation. A model provider whose system generates non-consensual intimate images is not liable unless they distribute them. Upstream prevention obligations would need separate legislation."
    }
  ],
  "international_comparison_hooks": [
    {
      "instrument": "EU AI Act Art 52(3) (deepfake transparency)",
      "alignment": "partial",
      "note": "EU requires disclosure that content is AI-generated. Australia prohibits distribution of specific types of AI-generated content. Different approaches to the same problem."
    }
  ],
  "extraction_notes": "Synthetic example for illustration. Not a real statute.",
  "_meta": {
    "prompt_version": "0.1",
    "model": "claude-opus-4-6",
    "toolkit_version": "0.1.0",
    "extracted_at": "2026-04-16T10:00:00Z",
    "source_url": "https://example.gov.au/SYNTHETIC-002"
  }
}
```

## Instructions

1. Read the full statute text provided.
2. Identify every provision relevant to AI governance, working through the seven extraction targets above.
3. For each provision, assess AI relevance honestly. If a provision has no meaningful connection to AI governance, skip it.
4. Populate framework alignment fields only where there is a genuine connection.
5. Be thorough on gaps. The gaps section is often the most valuable part of the extraction.
6. Output a single JSON object conforming to the schema. No commentary outside the JSON.
