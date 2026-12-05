# DocHazard

**Offensive document security testing and research framework.**

DocHazard is a modular toolkit for generating, transforming, validating, and
evaluating security test cases for document and file formats. The stable 1.0.0
release includes the PDF foundation, a multi-format inspection/validation layer,
the 40-module PDF security test library, the transformation engine, controlled
callback infrastructure, campaign execution, processor adapters, reporting, and
parser-differential comparison.

> **Status: 1.0.0 — Stable release.** PDF generation/transform/campaign workflows
> are stable for the implemented feature set. Multi-format support currently
> provides detection, structural/security inspection, validation, manifests, and
> differential/report integration for the formats listed below; it does not claim
> full format-specification rendering or repair.

## Authorized use only

Use DocHazard only against systems and documents you own or have explicit
permission to test. The project deliberately excludes credential theft,
arbitrary command execution, persistence, stealth and unrestricted data
extraction. Generated documents are never opened automatically. Generation and
transformation perform no network operations and run no subprocesses.

See [SECURITY.md](SECURITY.md) and [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md).

## What works in 1.0

- Installable `dochazard` Python package and CLI.
- Deterministic PDF object model: nulls, booleans, numbers, strings, names,
  arrays, dictionaries, streams and indirect references.
- Escaping and encoding for names, literal strings and hexadecimal strings.
- Classic xref tables, trailers, object offsets and stream lengths.
- Deterministic one-page PDF generation with metadata and a stable file ID.
- Structural validation of PDF bytes and files, including xref offsets,
  object headers, references, trailer fields, page-tree basics and stream
  framing.
- Declarative module registry with automatic category loading, filtering,
  selection, exclusion, metadata inspection and feature validation.
- 40 test modules: actions, annotations, JavaScript, forms/XFA, embedded
  content, and metadata/XML.
- Validation of module features after generation.
- 19 registered transformations: encodings, whitespace, dictionary and object
  ordering, deterministic renumbering, Flate compression and controlled
  malformed variants.
- Transformation levels 0-4, deterministic seeds, explicit validity
  expectations, and validation of the transformed output.
- Controlled callback infrastructure with local receiver, callback client,
  correlation IDs, event storage and network-disabled mode.
- Campaign engine with deterministic module execution, transforms, callback
  observations, processor results and failure isolation.
- Configurable PDF processor adapters for `qpdf`, `pdfinfo`, `pdftotext` and
  `mutool`.
- JSON and Markdown reporting from actual campaign results.
- Parser-differential comparison of processor results and document structures.
- Multi-format adapter registry with content-signature detection, extension/MIME
  comparison, inspection, structural/security validation, and capability metadata.
- Format support for PDF, PNG, JPEG, GIF, WebP, TIFF, BMP, TXT, Markdown, HTML,
  XML, SVG, RTF, DOCX, PPTX, XLSX, ODT, ODS, ODP, EPUB, GZIP, and TAR.
- Deterministic format fixtures, mutations, format-specific transforms/manifests,
  and differential/report integration.
- TOML configuration plus environment overrides.
- Text and JSON structured logging.
- Atomic output writes that refuse to overwrite files unless `--force` is used.
- Unit, integration, property, regression and CLI tests.

## Installation

Requires Python 3.12 or newer.

From a local checkout:

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

For development tools:

```bash
python -m pip install -e '.[dev]'
```

From a built wheel (clean-environment smoke test flow):

```bash
python3 -m venv .venv-wheel
. .venv-wheel/bin/activate
python -m pip install --upgrade pip
python -m pip install dist/dochazard-1.0.0-py3-none-any.whl
dochazard --version
```

From PyPI (when the release is published):

```bash
python -m pip install dochazard
```

Optional external validators such as `pdfinfo` are detected by `dochazard
doctor` but are not required.

## Quick start

```bash
dochazard --version
dochazard doctor
dochazard modules list
dochazard generate --output ./artifacts --seed 42
dochazard validate ./artifacts/minimal.pdf
```

Generate a specific security test module:

```bash
dochazard generate --module PDF-ACTION-001 --output ./artifacts
```

Generate every module in a category, excluding one module:

```bash
dochazard generate --category javascript \
  --exclude PDF-JS-008 \
  --output ./artifacts
```

Inspect a module:

```bash
dochazard modules info PDF-JS-001
dochazard modules info PDF-JS-001 --json
```

Transform a PDF:

```bash
dochazard transform ./artifacts/minimal.pdf --level 2 --output ./artifacts/level2.pdf
```

List available transformations:

```bash
dochazard transform --list
```

Start a local callback receiver:

```bash
dochazard callback start --host 127.0.0.1 --port 8080
dochazard callback events
```

Run a campaign:

```bash
dochazard campaign create \
  --name local-parser-assessment \
  --campaign-id camp-2026-12-05 \
  --modules PDF-ACTION-001,PDF-JS-001 \
  --output ./campaigns/local.json

dochazard campaign run --config ./campaigns/local.json
dochazard campaign report --config ./campaigns/local.json --format markdown
```

Build a report directly from a campaign:

```bash
dochazard report --config ./campaigns/local.json --format json
```

Check processor availability and compare processor results:

```bash
dochazard targets list
dochazard targets check
dochazard differential --artifact ./artifacts/pdf-action-001.pdf --processors pdfinfo --json
```

Inspect supported formats and detect/inspect files:

```bash
dochazard formats list
dochazard detect ./sample.docx
dochazard inspect ./sample.docx
dochazard processors list
```

Machine-readable output:

```bash
dochazard modules list --json
dochazard generate --module PDF-FORM-001 --json
dochazard transform input.pdf --level 3 --json
```

## CLI overview

```bash
dochazard [--config PATH] [--verbose | --quiet] [--log-format text|json] COMMAND

Commands:
  doctor                     Check the local environment, modules and optional external tools.
  modules list               List modules, optionally filtered by category.
  modules info               Show module metadata.
  modules categories         Show categories and counts.
  formats list               List registered format adapters and capabilities.
  detect                     Detect file format by content signatures and compare signals.
  inspect                    Inspect a file with the selected format adapter.
  generate                   Generate the foundation PDF or selected modules.
  transform                  Apply a transformation pipeline to a PDF.
  validate                   Validate PDF structure without opening the document.
  callback start             Start a local callback receiver.
  callback stop              Stop the local callback receiver.
  callback events            List received callback events.
  callback send              Send a controlled callback event.
  campaign create            Create a campaign configuration.
  campaign run               Run a campaign.
  campaign status            Show the last campaign result.
  campaign report            Build a campaign report.
  targets list               List configured processor adapters.
  targets check              Check processor availability.
  processors list            List processor capability/compatibility matrix.
  report                     Build a JSON or Markdown campaign report.
  differential               Compare processor results and document structures.
  config show                Show the resolved configuration.
  config path                Show the configuration file in use.
```

Global options must appear before the command:

```bash
dochazard --verbose --log-format json doctor
```

## Module library

| Category | Modules | ID prefix | Coverage |
|---|---:|---|---|
| Actions | 8 | `PDF-ACTION-` | URI, Launch, Named, GoTo, GoToR, SubmitForm, ImportData and page additional actions |
| Annotations | 6 | `PDF-ANNOTATION-` | Link, Text, FileAttachment, Widget, appearance streams and malformed rectangles |
| JavaScript | 8 | `PDF-JS-` | OpenAction, name tree, page, annotation, action chains, hex strings, streams and alternative syntax |
| Forms/XFA | 6 | `PDF-FORM-` | AcroForm text fields, field actions, SubmitForm, XFA, field/widget associations and malformed fields |
| Embedded content | 6 | `PDF-EMBED-` | EmbeddedFiles trees, attachments, associated files, MIME and Unicode filename variations and malformed filespecs |
| Metadata/XML | 6 | `PDF-METADATA-` | XMP streams, namespaces, internal entities, malformed XML, character references and namespace inconsistencies |

## Format feature matrix

| Format family | Formats | Detection | Inspection | Structural/security validation | Notes |
|---|---|---:|---:|---:|---|
| PDF | PDF | Yes | Yes | Yes | Existing PDF core/generator/transform support remains primary. |
| Images | PNG, JPEG, GIF, WebP, TIFF, BMP | Yes | Yes | Yes (header/structure checks) | Metadata/structure inspection only; no pixel decode/rendering. BMP truncation validation has a known gap tracked in `todo.md`. |
| Text/markup | TXT, Markdown, HTML, XML, SVG, RTF | Yes | Yes | Yes (format-specific) | Heuristic/structural parsers; no full HTML/CSS/CommonMark/RTF spec engines. |
| Office/ODF/EPUB | DOCX, PPTX, XLSX, ODT, ODS, ODP, EPUB | Yes | Yes | Yes (package/structure/security checks) | ZIP/container inspection with bounded reads; no full Office/ODF rendering. |
| Archives | GZIP, TAR | Yes | Yes | Yes | Bounded decompression/read limits; no extraction to disk. |

Every module declares an ID, name, description, category, target feature,
expected document and security behavior, safety classification, external
interaction level, references and a feature validator. Modules using external
targets default to the reserved `.invalid` domain; an explicit target can be
supplied with `--external-target`.

The four malformed-feature modules still produce structurally valid PDF files;
their malformed feature is intentional and is verified by the module validator.
Malformed transformation variants may produce structurally invalid PDFs and
are classified as such.

## Transformation levels

| Level | Purpose | Expected validity |
|---|---|---|
| 0 | Identity / reserialization | Depends on input |
| 1 | Safe representation changes: name/string encoding and whitespace | Valid |
| 2 | Structural variation: renumbering, dictionary and object ordering | Valid |
| 3 | Level 2 plus Flate stream compression | Valid |
| 4 | Level 3 plus a controlled malformed byte transform | Invalid |

Every transformation declares its input requirements, output guarantees,
semantic-equivalence expectation, validity expectation, reversibility and
validation requirements. `apply_pipeline` serializes the document once, applies
byte-level transforms afterwards, and validates the final bytes unless
`--no-validate` is used.

Validity statuses are explicit:

- `verified-valid`: validation passed and the pipeline expected a valid result.
- `verified-invalid`: validation failed and the pipeline expected an invalid
  result.
- `validity-mismatch`: the observed result disagreed with the declaration.
- `validation-skipped`: validation was disabled.

A transformed document is never described as valid without validation.

## Callback and campaign workflow

DocHazard uses a local callback receiver for controlled external-interaction
testing. The receiver binds to loopback by default and accepts correlation
queries. The callback client sends events only when network access is enabled.

```bash
dochazard callback start --host 127.0.0.1 --port 8080
dochazard callback send \
  --campaign-id camp-1 \
  --module-id PDF-ACTION-001 \
  --artifact-sha256 <artifact-sha256> \
  --url http://127.0.0.1:8080/callback
dochazard callback events
```

Campaigns are deterministic and may include module transforms, callback
observations, processor results and failure isolation.

```yaml
campaign:
  name: local-parser-assessment
  campaign_id: camp-2026-12-05
  modules:
    - PDF-ACTION-001
    - PDF-JS-001
  transforms:
    level: 2
  seed: 4812
  execution:
    timeout: 30
    max_documents: 10
    network: false
  output:
    directory: ./results
```

Reports use evidence-based terminology and distinguish generated, validated,
executed, observed, suspected and confirmed outcomes.

## Configuration

DocHazard looks for `./dochazard.toml`, then
`~/.config/dochazard/config.toml`, or accepts `--config PATH`.

```toml
[dochazard]
output_dir = "artifacts"
seed = 42
log_level = "warning"
log_format = "text"
max_artifact_bytes = 52428800
network_enabled = false
validate_after_generate = true
```

Environment variables override file values:

```
DOCHAZARD_CONFIG
DOCHAZARD_OUTPUT_DIR
DOCHAZARD_SEED
DOCHAZARD_LOG_LEVEL
DOCHAZARD_LOG_FORMAT
DOCHAZARD_MAX_ARTIFACT_BYTES
DOCHAZARD_NETWORK
DOCHAZARD_VALIDATE_AFTER_GENERATE
```

`network_enabled` is recorded in configuration; the controlled callback client
respects it and generation and transformation remain local-only by default
regardless of the setting. `validate_after_generate = true` is the default; setting
it to `false` skips the pre-write structural check and is not recommended.

## PDF engine

The construction pipeline is:

```
DocumentSpec or ModuleContext
    -> PdfDocument (indirect object table)
    -> serializer (objects, streams, escaping)
    -> xref table + trailer
    -> complete PDF bytes
    -> structural and feature validation
    -> atomic write
```

The transformation pipeline is:

```
input bytes
    -> load_pdf (classic xref)
    -> document transformations and serialization options
    -> one deterministic serialization pass
    -> byte-level transforms
    -> structural validation
    -> validity classification
    -> atomic write
```

The object model is explicit rather than string-concatenated. Object
references are checked during validation, stream lengths are derived from the
actual payload, and serialization is deterministic for the same document and
options.

## Validation

`dochazard validate` checks structure without rendering, opening or executing
the PDF. It reports evidence, not exploitability:

- Header, `%%EOF` and `startxref`.
- Classic xref table structure and object offsets.
- Object header number/generation versus xref entries.
- Stream framing and `/Length` consistency.
- Reference resolution for all indirect objects and trailer root/info.
- Trailer `/Size`, `/Root`, `/Info` and `/ID` shape.
- Catalog and basic page-tree fields.

Module validation additionally checks that the intended PDF feature exists.
Warnings are distinguished from errors. A valid file is not a safe file.

## Current limitations

- Classic xref tables only; cross-reference streams, object streams and
  incremental updates are rejected by the loader.
- No encryption, signatures or repair of arbitrary malformed input.
- Malformed byte transformations intentionally produce invalid PDFs; some
  readers may still repair them.
- The tool does not claim that a generated or accepted document is
  exploitable.
- Generated artifacts do not yet have a separate per-artifact manifest file;
  generation JSON records module metadata and validation evidence.

## Roadmap

- Future hardening for large campaigns, bounded memory use, and release metadata.

## Project layout

```
dochazard/
  cli.py                CLI commands and exit codes
  config.py             TOML and environment configuration
  core/
    objects.py          PDF value model
    serializer.py       deterministic object serialization
    parser.py           strict parser used for validation and loading
    xref.py             classic xref construction and parsing
    trailer.py          trailer construction
    document.py         document assembly
    loader.py           classic-xref PDF loader for transformations
    validation.py       structural validation
    references.py       reference walking/checking
    streams.py          stream/content helpers
  generators/
    base.py             foundation PDF generator
    builder.py          shared module document assembly
    helpers.py          action, annotation and appearance helpers
  modules/
    manifest.py         module metadata and validation contract
    registry.py         registry, filtering and selection
    validation.py       structural plus feature validation
    actions/            action modules
    annotations/        annotation modules
    javascript/         JavaScript modules
    forms/              AcroForm/XFA modules
    embedded/           embedded-content modules
    metadata/           XMP/XML modules
  transforms/
    base.py             transformation contract
    registry.py         transformation registry and levels
    pipeline.py         application, validation and classification
    encoding.py         name and string encodings
    whitespace.py       whitespace variations
    structure.py        ordering and renumbering
    compression.py      Flate compression
    malformed.py        controlled malformed transforms
  callback/
    base.py             callback event model and configuration
    client.py           controlled callback client
    receiver.py         local callback receiver
    store.py            callback event storage
    correlation.py     correlation identifiers
  campaign/
    base.py             campaign configuration
    engine.py           campaign execution
    result.py           campaign test and result models
    config.py           campaign configuration loader
  processors/
    base.py             processor contracts
    adapters.py         qpdf/pdfinfo/pdftotext/mutool adapters
    manager.py          processor manager
  reports/
    __init__.py         JSON and Markdown report builders
  differential/
    __init__.py         processor and structural comparison
  utils/                filesystem, hashing, identifiers, logging
docs/                   architecture, security model, audit, plan, guides
tests/                  unit, integration, property, regression
```

## Documentation

- [docs/INSTALLATION.md](docs/INSTALLATION.md)
- [docs/USAGE.md](docs/USAGE.md)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md)
- [docs/REFERENCE_AUDIT.md](docs/REFERENCE_AUDIT.md)
- [docs/FEATURE_MATRIX.md](docs/FEATURE_MATRIX.md)
- [docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md)
- [docs/MODULE_DEVELOPMENT.md](docs/MODULE_DEVELOPMENT.md)
- [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md)
- [docs/EXAMPLES.md](docs/EXAMPLES.md)

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Contributions must preserve the
authorized-use boundary, keep generation and execution separate, and add tests
for every behavior change.

## License

MIT. See [LICENSE](LICENSE).
