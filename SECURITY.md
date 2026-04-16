# Security Policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 0.1.x   | Yes       |

## Reporting a vulnerability

If you discover a security vulnerability, please report it responsibly:

1. **Do not** open a public GitHub issue.
2. Email the maintainer directly (see CITATION.cff for contact).
3. Include a description of the vulnerability, steps to reproduce, and any relevant logs.
4. You should receive a response within 7 days.

## Scope

This toolkit processes legislation from public government APIs. The primary security considerations are:

### Subprocess execution (pandoc)

The pipeline invokes `pandoc` as a subprocess to convert `.docx` files to Markdown. Pandoc is an arbitrary binary dependency. If you are running this toolkit:

- Use it only with trusted input sources (official government legislation APIs).
- Do not point it at arbitrary `.docx` files from untrusted origins.
- Ensure your pandoc installation is from an official source and kept up to date.

### API keys

Some jurisdiction APIs require API keys. These should be stored in environment variables (`REGARCH_<JURISDICTION>_API_KEY`), never committed to the repository. The `.pre-commit-config.yaml` includes gitleaks to catch accidental secret commits.

### Output data

Extraction outputs are JSON files containing analysed legislation text. They do not contain personally identifiable information. However, the source legislation itself is subject to the terms of the publishing government.

## Dependencies

This project uses minimal dependencies. See `pyproject.toml` for the full list. All dependencies are pinned via `uv.lock` for reproducibility.
