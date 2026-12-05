# Changelog

All notable changes to DocHazard are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
semantic versioning.

## [0.1.0] - 2026-12-05

### Added

- Python package and `dochazard` console entry point.
- Typer CLI with global configuration, verbose/quiet modes and JSON logging.
- `doctor`, `generate`, `validate`, `config show` and `config path` commands.
- TOML configuration with environment overrides and validation.
- Typed PDF object model: null, boolean, number, string, name, array,
  dictionary, stream, indirect reference and indirect object.
- Deterministic serializer with name escaping, literal/hex strings, number
  formatting and derived stream lengths.
- Classic cross-reference table construction and parsing.
- Trailer construction with deterministic file IDs.
- `PdfDocument` assembly with object-number validation and reference checks.
- Minimal deterministic PDF generator with catalog, page tree, page, content,
  font and info objects.
- Structural validator covering header, EOF, startxref, xref offsets, object
  headers, stream framing, references, trailer shape and page-tree basics.
- SHA-256 artifact hashing.
- Atomic output writes that refuse overwrite unless `--force` is used.
- Configurable artifact size limit.
- Unit, integration, property, regression and CLI tests.
- Reference audit, feature matrix, architecture, security model,
  implementation plan, installation, usage, examples, testing and module
  development documentation.

### Security

- Runtime generation performs no network operations.
- Generated documents are never opened or executed by the framework.
- No runtime subprocess execution or shell interpolation.
- Validation is structural only and does not claim exploitability.

### Known limitations

- Classic xref tables only; no cross-reference streams, object streams or
  incremental updates.
- No security test-case modules, transformations, callback receiver, campaign
  engine, processor adapters or reports yet.
- No encryption or signature support.
