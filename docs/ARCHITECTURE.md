# Architecture

This document describes the implemented architecture of DocHazard 1.0.0.
Components from earlier phases are implemented and documented here; no
placeholder implementations are shipped.

## 1. Design goals

1. **Explicit PDF representation.** Complex structures are built from typed
   objects, not concatenated strings.
2. **Deterministic output.** The same inputs, seed and options produce the same
   bytes.
3. **Separate generation from execution.** Generating or transforming a test
   document never opens it, runs a subprocess or contacts a remote endpoint.
4. **Evidence over claims.** Validation reports structural facts and warnings;
   it does not label a document as safe or vulnerable.
5. **Small dependency surface.** Core PDF functionality uses the Python
   standard library. Typer is the only runtime dependency.
6. **Declarative extension.** Modules and transformations declare metadata,
   expected behavior and validation requirements, and are loaded by category or
   registry rather than hand-maintained lists.

## 2. Package map

```
dochazard/
├── __init__.py          version and application name
├── __main__.py          python -m dochazard entry point
├── cli.py               Typer commands, JSON output, exit codes
├── config.py            TOML/environment configuration
├── core/
│   ├── objects.py       PDF value objects and Python conversion
│   ├── serializer.py    deterministic serialization and options
│   ├── parser.py        strict parser for validation and tests
│   ├── xref.py          classic xref construction/parsing
│   ├── trailer.py       trailer dictionary construction
│   ├── document.py      indirect object table and full-file assembly
│   ├── loader.py        classic-xref loader for transformations
│   ├── references.py    reference walking and resolution checks
│   ├── streams.py       stream and text-content helpers
│   └── validation.py    structural validation result model
├── generators/
│   ├── base.py          foundation document generator
│   ├── builder.py       shared module document assembly
│   └── helpers.py       action, annotation and appearance helpers
├── modules/
│   ├── manifest.py      module metadata, checks and context
│   ├── registry.py      registry, filtering, selection and exclusion
│   ├── validation.py    structural plus feature validation
│   ├── checks.py        reusable feature-check helpers
│   ├── actions/         action modules
│   ├── annotations/     annotation modules
│   ├── javascript/      JavaScript modules
│   ├── forms/           AcroForm and XFA modules
│   ├── embedded/        embedded-content modules
│   └── metadata/        XMP and XML modules
├── transforms/
│   ├── base.py          transformation contract and state
│   ├── registry.py      transformation registry and level pipelines
│   ├── pipeline.py      application, validation and classification
│   ├── encoding.py      name and string encodings
│   ├── whitespace.py    whitespace variations
│   ├── structure.py     dictionary/object ordering and renumbering
│   ├── compression.py   Flate stream compression
│   └── malformed.py     controlled malformed transforms
├── callback/
│   ├── base.py          callback event model and configuration
│   ├── client.py        controlled callback client
│   ├── receiver.py      local callback receiver
│   ├── store.py         callback event storage
│   └── correlation.py   correlation identifier generation
├── campaign/
│   ├── base.py          campaign configuration
│   ├── config.py        campaign configuration loader
│   ├── engine.py        campaign execution
│   └── result.py        campaign test and result models
├── formats/
│   ├── base.py          format adapter protocol and report helpers
│   ├── models.py        shared detection, finding and limit models
│   ├── registry.py      adapter registry, detection and inspection
│   ├── detection.py     extension, MIME and magic-byte comparison
│   ├── images.py        PNG, JPEG, GIF, WebP, TIFF and BMP adapters
│   ├── text.py          text, Markdown, HTML, XML, SVG and RTF adapters
│   ├── office.py        DOCX, PPTX, XLSX, ODF and EPUB adapters
│   ├── archives.py      GZIP and TAR adapters
│   ├── ziputil.py       bounded ZIP container inspection
│   ├── xmlutil.py       bounded entity-safe XML parser
│   ├── pdf.py           PDF adapter
│   ├── polyglot.py      signature and polyglot indicators
│   ├── inventory.py     embedded-content inventory
│   ├── budget.py        inspection time budget
│   └── validation.py    structural and security assessment split
├── testing/
│   ├── generators.py    deterministic fixtures for every format
│   ├── fixtures.py      fixture catalog and dispatch
│   ├── mutations.py     controlled malformed generation
│   ├── transforms.py    format-specific transformation interfaces
│   └── manifests.py     format test manifests and evaluators
├── processors/
│   ├── base.py          processor contracts and normalized results
│   ├── adapters.py      PDF, image, office, archive and file adapters
│   └── manager.py       capability discovery and compatibility matrix
├── reports/
│   └── __init__.py      JSON and Markdown report builders
├── differential/
│   └── __init__.py      processor, metadata, structure and report comparison
└── utils/
    ├── filesystem.py    path resolution, atomic writes, PDF discovery
    ├── hashing.py       SHA-256 helpers
    ├── identifiers.py   deterministic identifiers and safe slugs
    └── logging.py       text/JSON logger configuration
```

Implemented namespaces include `formats/`, `testing/`, `callback/`,
`campaign/`, `processors/`, `reports/` and `differential/`. The `payloads/`
namespace is not part of the implemented package. No placeholder
implementations are shipped.

## 3. Core object model

`core/objects.py` defines:

| Type | PDF meaning |
|---|---|
| `PdfNull` | `null` |
| `PdfBool` | `true` / `false` |
| `PdfNumber` | integer or real |
| `PdfString` | literal or hexadecimal string bytes |
| `PdfName` | name body without the leading slash |
| `PdfArray` | ordered array |
| `PdfDictionary` | ordered dictionary keyed by bytes |
| `PdfStream` | dictionary plus payload bytes |
| `PdfReference` | `n g R` |
| `IndirectObject` | object number, generation and value |

`to_pdf` converts Python values. Strings become PDF strings, mapping keys
become names, sequences become arrays, and unsupported types raise `TypeError`.

Dictionaries preserve insertion order by default. `SerializationOptions` can
sort or reverse keys for transformation work.

`PdfStream` keeps `/Length` synchronized with its payload at construction.
Serialization recalculates `/Length` from `data`, so a caller cannot produce a
mismatched length accidentally unless a byte-level transformation deliberately
changes the stored length.

## 4. Serialization

`core/serializer.py` is a pure function from object graph to bytes:

- Names encode whitespace, delimiters, `#` and non-ASCII bytes as `#XX`.
- Literal strings escape parentheses, backslashes, control characters and
  non-ASCII bytes.
- Hexadecimal strings are uppercase.
- Real numbers are formatted in fixed-point notation, never exponent notation.
- Streams use the actual payload length.
- Indirect objects are framed as `n g obj ... endobj`.

`SerializationOptions` controls:

| Option | Values |
|---|---|
| `name_encoding` | `canonical`, `hex` |
| `string_encoding` | `auto`, `literal`, `hex` |
| `dictionary_order` | `preserve`, `sorted`, `reverse` |
| `spacing` | `compact`, `pretty` |

Determinism means:

- No timestamps are embedded by the engine.
- Dictionary order is the insertion order chosen by the generator unless a
  serialization option changes it.
- File IDs are derived from the serialized header and body when not supplied.
- Transformations use seeded `random.Random` instances, not module-global
  random state.

## 5. Document assembly, loading and xref

`core/document.py` maintains a mapping from object number to `IndirectObject`.
`to_bytes()` performs two passes:

1. Serialize objects in the requested order and record each byte offset.
2. Build the classic xref table, trailer and `startxref` value.

The file layout is:

```
%PDF-1.7
%<binary comment>
<indirect objects>
xref
0 <size>
<20-byte entries>
trailer
<< /Size ... /Root ... /Info ... /ID [...] >>
startxref
<offset of xref>
%%EOF
```

`core/loader.py` loads classic-xref PDFs back into a `LoadedPdf` object for
feature validation and transformations. It rejects encrypted files, incremental
updates and cross-reference streams. `LoadedPdf.to_document()` reconstructs a
`PdfDocument` for serialization.

`core/xref.py` parses classic xref tables. Cross-reference streams and
incremental updates are not implemented.

## 6. Validation pipeline

`core/validation.py` validates bytes without rendering or opening the file:

```
bytes
  -> size limit
  -> header/version and binary comment
  -> %%EOF and startxref
  -> classic xref parse
  -> trailer shape (/Size, /Root, /Info, /ID)
  -> per-entry object parse with strict offset
  -> object number/generation match
  -> reference resolution
  -> catalog and page-tree basics
  -> ValidationResult(valid, issues, sha256, version, object_count)
```

`ValidationIssue` separates errors from warnings. Any error makes
`ValidationResult.valid` false. The parser is intentionally strict about object
offsets and stream framing because those are the properties the serializer is
responsible for.

Validation is structural only. It does not execute JavaScript, resolve URLs,
open attachments or claim exploitability.

Module validation adds feature checks:

```
module.build(context)
  -> validate_pdf_bytes
  -> load_pdf
  -> module.validate_features(loaded)
  -> ModuleValidationResult(structural, checks, valid)
```

Malformed-feature modules still pass structural validation; their feature
checks confirm that the intended malformed dictionary is present.

## 7. Module library

`modules/manifest.py` defines:

- `ModuleManifest`: ID, name, description, category, target feature, expected
  document and security behavior, safety classification, external-interaction
  level, required configuration, references, tags, version and structural
  validity expectation.
- `ModuleContext`: seed, optional external target, optional title/text and
  string parameters.
- `ModuleCheck`: a named pass/fail result with error or warning severity.
- `Module`: generator plus feature validator.

`modules/registry.py` imports the six category packages, registers their
`MODULES` tuples and supports listing, category filtering, ID selection,
selection groups, exclusion, required-configuration checks and summaries.

Each category package exposes a `MODULES` tuple. Generators build documents on
`generators/builder.py`; feature validators use `modules/checks.py` to inspect
the loaded object graph.

Module validation is evidence-based: a passing check confirms feature
presence, not exploitability or reader behavior.

## 8. Transformation engine

`transforms/base.py` defines:

- `TransformationManifest`: ID, name, description, level, phase, input
  requirements, output guarantees, semantic-equivalence expectation, validity
  expectation, reversibility, validation requirements, determinism marker and
  tags.
- `TransformState`: accumulated serialization options, optional object order
  and notes.
- `Transformation`: a document-phase or byte-phase callable.

Document-phase transforms mutate the loaded `PdfDocument` or accumulate
serialization options. Byte-phase transforms operate on the fully serialized
document.

`transforms/registry.py` registers 19 transformations and defines level
pipelines:

| Level | Pipeline |
|---|---|
| 0 | identity |
| 1 | hex names, hex strings, pretty whitespace |
| 2 | renumbering, sorted dictionaries, level 1, seeded object order |
| 3 | level 2 plus Flate compression |
| 4 | level 3 plus a malformed stream-length transform |

`transforms/pipeline.py`:

```
bytes
  -> load_pdf
  -> document transforms (object-order transforms moved last)
  -> one serialization pass with accumulated options
  -> byte transforms in selection order
  -> structural validation unless disabled
  -> expected_validity + observed validity_status
```

Expected validity is derived from the selected manifests. If any transform
expects invalid, the pipeline expects invalid. If all expect valid, it expects
valid. Otherwise it is input-dependent.

## 9. Generation

`generators/base.py` implements `DocumentSpec` and the foundation PDF:

- One page, US Letter media box.
- Helvetica Type 1 font.
- Text content stream with escaped strings.
- Catalog, page tree, page, content, font and info objects.
- Deterministic title/body/author/subject and seed metadata.
- Derived file identifier.

`generators/builder.py` builds module documents with a catalog, page tree, page,
font and info dictionary. Modules add annotations, actions, form fields, name
trees, embedded files, metadata streams and malformed features on top of that
assembly.

## 10. CLI flow

```
process start
  -> global options
  -> load_config() + environment overrides
  -> configure_logging()
  -> command
       doctor    : environment, module/transformation counts, optional tools
       modules   : list/info/categories
       generate  : foundation or module artifact -> validate -> write
       transform : load -> pipeline -> validate/classify -> write
       validate  : discover PDFs -> validate each -> exit status
       config    : show resolved configuration/path
```

Exit codes:

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | operational failure (invalid document, I/O, refusal to overwrite, validity mismatch) |
| 2 | usage or configuration error |

`generate` validates before writing by default. If validation fails, no artifact
is created. `transform` validates by default and classifies the result; level 4
normally exits 0 because an invalid result is the declared outcome. `validate`
returns 1 if any discovered PDF is invalid or unreadable.

## 11. Filesystem and safety

`utils/filesystem.py`:

- Resolves a CLI output argument to a file or directory.
- Creates parent directories explicitly.
- Refuses to overwrite an existing file unless `force=True`.
- Writes to a temporary file in the destination directory, fsyncs it, then
  atomically links or replaces it.
- Enforces a configurable maximum artifact size.
- Discovers PDFs recursively in deterministic sorted order.

Generated files are not opened, executed, or sent anywhere.

## 12. Configuration and logging

`config.py` loads `[dochazard]` from TOML, then applies environment overrides.
Unknown keys are rejected to catch typos. Values are validated in `Config`.

`utils/logging.py` configures the `dochazard` logger tree with a text or JSON
formatter on stderr. Command output (including JSON reports) stays on stdout.

## 13. Implemented component boundaries

These boundaries are design constraints and are enforced by tests:

- **Callbacks:** generation embeds a configured correlation URL; the local
  receiver binds to loopback by default and accepts correlation queries.
  External callback endpoints require explicit configuration.
- **Targets:** adapters run an explicitly configured executable with an
  argument list, timeout, bounded output and no shell.
- **Campaigns:** orchestration isolates failures, records per-test results and
  supports deterministic replay through seeds and module selection.
- **Reporting:** reports are built from recorded evidence, not from expected
  behavior or generated filenames.
- **Differential:** processor results and document structures are compared to
  reproduce observed discrepancies.

## 14. Format inspection and security assessment

`formats/registry.py` loads adapters from the image, text, office, archive and
PDF modules. Detection is content-driven; extensions and MIME values are
compared as secondary signals.

`formats/validation.py` separates:

- `StructuralValidation`: detection, truncation, malformed state, errors and
  warnings.
- `SecurityAssessment`: active content, external references, embedded content,
  suspicious inventory items, polyglot indicators, observations and risk level.

`formats/polyglot.py` scans content signatures and reports embedded formats.
`formats/inventory.py` classifies container entries and findings.
`formats/budget.py` and `InspectionLimits` bound time, bytes, entries, depth,
decompressed output, text and nesting.

The XML parser blocks external entity resolution and enforces node, depth and
text limits. ZIP inspection reads members in memory and never extracts to disk.

## 15. Security-testing and processor layers

`testing/generators.py` produces deterministic safe fixtures for every format.
`testing/mutations.py` applies controlled malformed mutations.
`testing/transforms.py` provides format-specific byte transformations.
`testing/manifests.py` declares format test manifests with expected findings and
evaluates them through the validation layer.

`processors/base.py` defines processor specifications, operations, raw results
and normalized results. `processors/adapters.py` provides PDF, image, office,
archive and file adapters. `processors/manager.py` discovers capabilities and
builds compatibility matrices.

`differential/__init__.py` compares processor results, normalized results,
metadata, structures, diagnostics and full inspection reports. The comparison
layer is format-agnostic; PDF object comparison remains available for PDF
workflows.
