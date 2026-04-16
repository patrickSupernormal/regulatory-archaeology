# prompts/

Extraction prompts and JSON schemas for the regulatory-archaeology toolkit.

## Convention

Each prompt is a markdown file with YAML frontmatter. The frontmatter declares the prompt's interface; the body is the prompt itself.

### Frontmatter fields

| Field | Type | Description |
|-------|------|-------------|
| `name` | string | Machine-readable prompt identifier |
| `version` | string | Semver-ish version (e.g. "0.1", "1.0") |
| `description` | string | One-line human-readable description |
| `model` | string | Target model identifier |
| `max_turns` | integer | Maximum conversation turns for the extraction |
| `temperature` | number | Model temperature (0 for deterministic extraction) |
| `inputs` | list | Named inputs the prompt expects |
| `outputs` | list | Named outputs the prompt produces |

### Schemas

JSON Schema files live in `schemas/`. Each prompt references its schema by relative path. Schemas use JSON Schema draft-07.

## Versioning

- **Minor changes** (clarifying language, fixing typos, adjusting examples): update the `version` field in-place (e.g. "0.1" to "0.2").
- **Major changes** (new extraction targets, schema-breaking changes, different output shape): create a new file with the version in the name (e.g. `extract_provisions.v2.md`). Keep the old file for reproducibility.
- Git tags track releases. The `version` field in frontmatter is the prompt's own version, independent of the repo release version.

## Using with Claude Code CLI

Run an extraction against a statute markdown file:

```bash
claude -p prompts/extract_provisions.md \
  --input-file statute.md \
  --bare \
  --no-session-persistence \
  --json-schema prompts/schemas/extraction.schema.json \
  --model claude-opus-4-6 \
  --max-turns 3
```

### Where the output lands

When using `--json-schema`, the structured output is in the `.structured_output` field of the response, **not** `.result`. This is a common gotcha.

```bash
# correct
claude -p prompts/extract_provisions.md \
  --input-file statute.md \
  --bare --no-session-persistence \
  --json-schema prompts/schemas/extraction.schema.json \
  --model claude-opus-4-6 \
  --max-turns 3 \
  | jq '.structured_output'

# wrong -- .result does not contain structured output
# | jq '.result'
```

### Piping to a file

```bash
claude -p prompts/extract_provisions.md \
  --input-file statute.md \
  --bare --no-session-persistence \
  --json-schema prompts/schemas/extraction.schema.json \
  --model claude-opus-4-6 \
  --max-turns 3 \
  | jq '.structured_output' > extraction/output.json
```

## Files

```
prompts/
  extract_provisions.md              <- v0.1 extraction prompt
  README.md                          <- this file
  schemas/
    extraction.schema.json           <- JSON Schema (draft-07) for extraction output
```
