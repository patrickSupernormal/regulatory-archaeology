# Contributing to regulatory-archaeology

Thanks for your interest in contributing. This project maps gaps in AI governance legislation, and contributions that extend coverage to new jurisdictions are particularly welcome.

## Before you start

**Open an issue first.** Before writing code, open a GitHub issue describing what you want to do. This prevents wasted effort if the change overlaps with something already in progress or falls outside the project's scope.

## Development setup

1. Clone the repo and install dependencies:

```bash
git clone https://github.com/patrickSupernormal/regulatory-archaeology.git
cd regulatory-archaeology
uv sync
```

2. Install pre-commit hooks:

```bash
pip install pre-commit
pre-commit install
```

This runs [ruff](https://docs.astral.sh/ruff/) for linting/formatting and [gitleaks](https://github.com/gitleaks/gitleaks) for secret detection on every commit.

3. Ensure Python 3.11+ is available:

```bash
python --version
```

## Making changes

1. Create a branch from `main`.
2. Make your changes. Follow the existing code style (enforced by ruff).
3. Run the linter before committing:

```bash
ruff check .
ruff format --check .
```

4. Commit with a clear message describing what changed and why.
5. Open a pull request against `main`.

## Adding a new jurisdiction

If you want to add support for a new country's legislation API, see the [jurisdiction adaptation guide](docs/guides/jurisdiction-adaptation.md) (forthcoming). The short version:

1. Implement the `LegislationSource` interface in `tools/sources/`.
2. Add a configuration file for the jurisdiction's API.
3. Test against the jurisdiction's public API.
4. Document any jurisdiction-specific quirks.

## Code style

- Python 3.11+ features are fine.
- Use type hints.
- ruff handles formatting and import sorting. Don't fight it.
- Keep functions focused and testable.

## Reporting bugs

Use the [bug report template](.github/ISSUE_TEMPLATE/bug.yml) on GitHub.

## Security

See [SECURITY.md](SECURITY.md) for reporting security vulnerabilities.

## License

By contributing, you agree that your contributions will be licensed under the Apache 2.0 License.
