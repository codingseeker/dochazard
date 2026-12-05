# DocHazard

**Offensive PDF security testing and research framework.**

DocHazard is a modular toolkit for generating, transforming, validating, and
evaluating PDF security test cases. It is intended for authorized penetration
tests, lab research, parser-differential studies, and controlled assessments of
PDF readers and document-processing pipelines.

> **Status: 0.1.0 — Foundation.** This release contains the PDF object model,
> deterministic serializer, classic cross-reference support, a minimal PDF
> generator, structural validation, configuration, logging, CLI bootstrap and
> tests. The security test-case library, transformations, callback receiver,
> campaigns, processor adapters and reports are planned for later phases and
> are **not** available yet.

## Authorized use only

Use DocHazard only against systems and documents you own or have explicit
permission to test. The project deliberately excludes credential theft,
arbitrary command execution, persistence, stealth and unrestricted data
extraction. Generated documents are never opened automatically, and version
0.1 performs no network operations.

See [SECURITY.md](SECURITY.md) and [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md).

## What works in 0.1

- Installable `dochazard` Python package and CLI.
- Deterministic PDF object model: nulls, booleans, numbers, strings, names,
  arrays, dictionaries, streams and indirect references.
- Escaping and encoding for names, literal strings and hexadecimal strings.
- Classic xref tables, trailers, object offsets and stream lengths.
- Deterministic one-page PDF generation with metadata and a stable file ID.
- Structural validation of PDF bytes and files, including xref offsets,
  object headers, references, trailer fields, page-tree basics and stream
  framing.
- TOML configuration plus environment overrides.
- Text and JSON structured logging.
- Atomic output writes that refuse to overwrite files unless `--force` is used.
- Unit, integration, property, regression and CLI tests.

## Installation

Requires Python 3.12 or newer.

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e .
```

For development tools:

```bash
pip install -e '.[dev]'
```

Optional external validators such as `pdfinfo` are detected by `dochazard
doctor` but are not required.

## Quick start

```bash
dochazard --version
dochazard doctor
dochazard generate --output ./artifacts --seed 42
dochazard validate ./artifacts/minimal.pdf
```

Generate to a specific file:

```bash
dochazard generate --output ./artifacts/demo.pdf --title "Demo" --text "Hello"
```

Validate every PDF in a directory:

```bash
dochazard validate ./artifacts
```

Machine-readable output:

```bash
dochazard generate --json --output ./artifacts
dochazard validate ./artifacts --json
```

## CLI overview (0.1)

```
dochazard [--config PATH] [--verbose | --quiet] [--log-format text|json] COMMAND

Commands:
  doctor      Check the local environment and optional external tools.
  generate    Generate the version 0.1 foundation PDF.
  validate    Validate PDF structure without opening the document.
  config show Show the resolved configuration.
  config path Show the configuration file in use.
```

Global options must appear before the command:

```bash
dochazard --verbose --log-format json doctor
```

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

In 0.1, `network_enabled` is recorded but no network code exists. Generation is
local-only regardless of the setting. `validate_after_generate = true` is the
default; setting it to `false` skips the pre-write structural check and is not
recommended.

## PDF engine

The construction pipeline is:

```
DocumentSpec
    -> PdfDocument (indirect object table)
    -> serializer (objects, streams, escaping)
    -> xref table + trailer
    -> complete PDF bytes
    -> structural validation
    -> atomic write
```

The object model is explicit rather than string-concatenated. Object
references are checked during validation, stream lengths are derived from the
actual payload, and serialization is deterministic for the same document.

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

Warnings are distinguished from errors. A valid file is not a safe file.

## Planned capabilities

These are roadmap items, not current features:

- **0.2:** module registry and a PDF security test-case library covering
  actions, JavaScript structures, annotations, forms/XFA, metadata, embedded
  content and malformed structures.
- **0.3:** transformation engine for encoding, structural variation,
  compression and deterministic pipelines.
- **0.4:** controlled callback infrastructure, SSRF-oriented test cases and
  XML parser tests.
- **0.5:** campaign engine, processor adapters and bounded subprocess
  execution.
- **0.6:** JSON/Markdown reporting and parser-differential evidence.
- **1.0:** complete documentation, stable CLI and module API, security review
  and example campaigns.

The planned CLI shape is documented in
[docs/IMPLEMENTATION_PLAN.md](docs/IMPLEMENTATION_PLAN.md). It is not
implemented in 0.1.

### Planned interface examples (not available in 0.1)

These examples document the intended direction only. They do not work today.

Module categories and selection:

```text
dochazard modules list --category actions
dochazard modules info PDF-ACTION-001
dochazard generate --module PDF-ACTION-001
```

Campaign:

```yaml
campaign:
  name: local-pdf-parser-assessment
  seed: 4812
  modules:
    - PDF-ACTION-001
    - PDF-SSRF-001
    - PDF-FORM-001
  execution:
    timeout: 10
    network: false
  output:
    directory: ./results
```

Reporting:

```text
dochazard campaign run campaign.yaml
dochazard report --format json
dochazard report --format markdown
```

See [docs/EXAMPLES.md](docs/EXAMPLES.md) for the full planned examples and the
implemented examples.

## Project layout

```
dochazard/
  cli.py              CLI commands and exit codes
  config.py           TOML and environment configuration
  core/
    objects.py        PDF value model
    serializer.py     deterministic object serialization
    parser.py         strict parser used for validation
    xref.py           classic xref construction and parsing
    trailer.py        trailer construction
    document.py       document assembly
    validation.py     structural validation
    references.py     reference walking/checking
    streams.py        stream/content helpers
  generators/base.py  foundation PDF generator
  utils/              filesystem, hashing, identifiers, logging
docs/                 architecture, security model, audit, plan, guides
tests/                unit, integration, property, regression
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
for every behaviour change.

## License

MIT. See [LICENSE](LICENSE).
