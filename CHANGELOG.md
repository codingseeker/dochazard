# Changelog

All notable changes to DocHazard are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
semantic versioning.

## [1.0.0] - 2026-12-05

DocHazard 1.0.0 is the stable release combining the PDF foundation, the complete
security test module library, the transformation engine, the controlled callback
infrastructure, the campaign engine, processor adapters, reporting and
parser-differential comparison.

### Added

- Declarative module manifest and registry with automatic category loading,
  filtering, selection, exclusion, summary output and required-configuration
  checks.
- 40 security test modules across six categories:
  - 8 action modules: URI, Launch, Named, GoTo, GoToR, SubmitForm, ImportData
    and page additional actions.
  - 6 annotation modules: Link, Text, FileAttachment, Widget, appearance
    streams and malformed rectangles.
  - 8 JavaScript modules: OpenAction, name tree, page, annotation, action
    chains, hexadecimal strings, streams and alternative syntax.
  - 6 form/XFA modules: AcroForm fields, field actions, SubmitForm, XFA,
    field/widget associations and malformed fields.
  - 6 embedded-content modules: EmbeddedFiles trees, attachments, associated
    files, MIME variations, Unicode filenames and malformed filespecs.
  - 6 metadata/XML modules: XMP streams, namespaces, internal entities,
    malformed XML, character references and namespace inconsistencies.
- Module feature validators and combined structural plus feature validation.
- `dochazard modules list`, `modules info`, `modules categories` and
  module-aware `generate` options (`--list`, `--module`, `--category`, `--all`,
  `--exclude`, `--external-target`).
- Classic-xref PDF loader used by transformations and feature checks.
- Serialization options for hexadecimal names, literal or hexadecimal strings,
  dictionary ordering and pretty/compact whitespace.
- 19 registered transformations covering name and string encodings,
  whitespace, dictionary ordering, object ordering, deterministic object
  renumbering, Flate compression and controlled malformed variants.
- Transformation pipeline with levels 0-4, seeded determinism, single-pass
  serialization, post-transformation validation and explicit validity
  classification.
- `dochazard transform` with transformation listing, level selection, explicit
  transformation IDs, output validation and JSON output.
- Module, transformation, CLI, property and regression tests.

### Added

- Controlled callback infrastructure: local receiver, callback client, event
  store, correlation IDs and network-disabled mode.
- Campaign engine with deterministic module execution, transformation levels,
  callback observations, processor results and failure isolation.
- Processor adapters for `qpdf`, `pdfinfo`, `pdftotext` and `mutool` with
  availability checks, timeouts and bounded output.
- JSON and Markdown campaign reports built from actual campaign results.
- Parser-differential comparison of processor results and document structures.
- CLI commands for `callback`, `campaign`, `targets`, `report` and `differential`.
- Multi-format adapter registry with content-signature detection and extension/MIME
  comparison.
- Format inspection/validation support for PDF, PNG, JPEG, GIF, WebP, TIFF, BMP,
  TXT, Markdown, HTML, XML, SVG, RTF, DOCX, PPTX, XLSX, ODT, ODS, ODP, EPUB,
  GZIP, and TAR.
- Deterministic format fixtures, mutations, manifests, and format-specific
  transforms/validation.
- Normalized processor results, format-aware differential comparison, and
  campaign/report provenance metrics.
- CLI commands for `formats list`, `detect`, `inspect`, and `processors list`.

### Changed

- Package version is `1.0.0`.
- The CLI help and documentation describe the complete implemented feature set.

### Security

- Module generation and transformation perform no network operations and no
  subprocess execution.
- External-facing modules default to the reserved `.invalid` domain.
- Generated documents are never opened or executed.
- Malformed transformations are explicitly classified as expected-invalid.

### Known limitations

- Classic xref tables only; encrypted PDFs, incremental updates and xref
  streams are rejected by the loader.
- Generated artifacts do not yet have a separate per-artifact manifest file.
- Multi-format support is structural/security inspection oriented; it does not
  provide full rendering/parsing engines or automated repair.
- BMP truncation validation is currently incomplete (tracked in `todo.md`).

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
