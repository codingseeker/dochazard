# Release Notes

## 1.0.0

DocHazard 1.0.0 includes:

- PDF generation, validation, module library, transforms, callbacks, and campaign execution.
- Multi-format detection and inspection for PDF, images, text/markup, Office/ODF/EPUB, and archives.
- Deterministic fixtures, controlled mutations, format-specific transforms, and format test manifests.
- Structural-vs-security validation, polyglot indicators, and embedded-content inventory.
- Processor capability discovery, normalized results, and differential comparison.
- Campaign format selection, provenance/metrics, and JSON/Markdown/HTML/CSV/SARIF reporting.

## Verification

Local release verification performed:

- `ruff check dochazard tests`
- `ruff format --check dochazard tests`
- `mypy`
- `pytest -q`
- `python -m build`
- `python -m twine check dist/*`
- clean-venv wheel install and CLI smoke test

## Operational release steps

Repository-side release automation is configured by GitHub Actions workflows. External publication steps require repository/registry credentials and maintainer action:

- configure PyPI Trusted Publishing for the repository
- create a GitHub release/tag
- publish to PyPI
- verify PyPI installation
- attach release artifacts/checksums and publish release notes
