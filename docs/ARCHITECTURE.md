# Architecture

This document describes the implemented architecture of DocHazard 0.1.0.
Planned components are explicitly marked as future work.

## 1. Design goals

1. **Explicit PDF representation.** Complex structures are built from typed
   objects, not concatenated strings.
2. **Deterministic output.** The same inputs produce the same bytes.
3. **Separate generation from execution.** Generating a test document never
   opens it and never contacts a remote endpoint.
4. **Evidence over claims.** Validation reports structural facts and warnings;
   it does not label a document as safe or vulnerable.
5. **Small dependency surface.** Core PDF functionality uses the Python
   standard library. Typer is the only runtime dependency.
6. **Future modularity.** The object model, serializer and validator are
   reusable by later module, transformation, callback and campaign layers.

## 2. Package map (implemented)

```
dochazard/
├── __init__.py          version and application name
├── __main__.py          python -m dochazard entry point
├── cli.py               Typer commands, JSON output, exit codes
├── config.py            TOML/environment configuration
├── core/
│   ├── objects.py       PDF value objects and Python conversion
│   ├── serializer.py    deterministic object serialization
│   ├── parser.py        strict parser for validation and tests
│   ├── xref.py          classic xref construction/parsing
│   ├── trailer.py       trailer dictionary construction
│   ├── document.py      indirect object table and full-file assembly
│   ├── references.py    reference walking and resolution checks
│   ├── streams.py       stream and text-content helpers
│   └── validation.py    structural validation result model
├── generators/
│   └── base.py          foundation document generator
└── utils/
    ├── filesystem.py    path resolution, atomic writes, PDF discovery
    ├── hashing.py       SHA-256 helpers
    ├── identifiers.py   deterministic identifiers and safe slugs
    └── logging.py       text/JSON logger configuration
```

Not present in 0.1: `modules/`, `transforms/`, `callback/`, `campaign/`,
`targets/`, `reporting/`, `payloads/`. Their planned interfaces are described
in later sections and in `IMPLEMENTATION_PLAN.md`. No placeholder modules are
shipped.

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

`to_pdf` is a convenience conversion for Python values. Strings become PDF
strings, mapping keys become names, sequences become arrays, and unsupported
types raise `TypeError`.

Dictionaries preserve insertion order. This is not required by PDF, but it
makes serialization deterministic and easy to review.

`PdfStream` keeps `/Length` synchronized with its payload at construction.
Serialization recalculates `/Length` from `data`, so a caller cannot produce a
mismatched length accidentally.

## 4. Serialization

`core/serializer.py` is a pure function from object graph to bytes:

- Names encode whitespace, delimiters, `#` and non-ASCII bytes as `#XX`.
- Literal strings escape parentheses, backslashes, control characters and
  non-ASCII bytes.
- Hexadecimal strings are uppercase.
- Real numbers are formatted in fixed-point notation, never exponent notation.
- Streams use the actual payload length and are not compressed in 0.1.
- Indirect objects are framed as `n g obj ... endobj`.

Determinism means:

- No timestamps are embedded by the engine.
- Dictionary order is the insertion order chosen by the generator.
- File IDs are derived from the serialized header and body when not supplied.
- No random values are used by the foundation generator.

## 5. Document assembly and xref

`core/document.py` maintains a mapping from object number to `IndirectObject`.
`to_bytes()` performs two passes:

1. Serialize objects in numeric order and record each byte offset.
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

`core/xref.py` can also parse classic xref tables. It does not implement
cross-reference streams or incremental updates in 0.1.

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
open attachments, or claim exploitability.

## 7. Generation

`generators/base.py` implements `DocumentSpec` and the 0.1 foundation PDF:

- One page, US Letter media box.
- Helvetica Type 1 font.
- Text content stream with escaped strings.
- Catalog, page tree, page, content, font and info objects.
- Deterministic title/body/author/subject and seed metadata.
- Derived file identifier.

Later versions will add a module registry and security test generators on top
of the same object model.

## 8. CLI flow

```
process start
  -> global options
  -> load_config() + environment overrides
  -> configure_logging()
  -> command
       doctor   : environment and optional tool checks
       generate : DocumentSpec -> bytes -> validate -> write
       validate : discover PDFs -> validate each -> exit status
       config   : show resolved configuration/path
```

Exit codes:

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | operational failure (invalid document, I/O, refusal to overwrite) |
| 2 | usage or configuration error |

`generate` validates before writing by default. If validation fails, no artifact
is created. The check can be skipped with `validate_after_generate = false`, but
that is not recommended for the foundation generator. `validate` returns 1 if
any discovered PDF is invalid or unreadable.

## 9. Filesystem and safety

`utils/filesystem.py`:

- Resolves a CLI output argument to a file or directory.
- Creates parent directories explicitly.
- Refuses to overwrite an existing file unless `force=True`.
- Writes to a temporary file in the destination directory, fsyncs it, then
  atomically links or replaces it.
- Enforces a configurable maximum artifact size.
- Discovers PDFs recursively in deterministic sorted order.

Generated files are not opened, executed, or sent anywhere.

## 10. Configuration and logging

`config.py` loads `[dochazard]` from TOML, then applies environment overrides.
Unknown keys are rejected to catch typos. Values are validated in `Config`.

`utils/logging.py` configures the `dochazard` logger tree with a text or JSON
formatter on stderr. Command output (including JSON reports) stays on stdout.

## 11. Planned component boundaries

These boundaries are design constraints for later phases:

- **Modules (0.2):** a module receives a `PdfDocument` plus validated
  parameters and returns metadata plus object additions. Modules do not write
  files or execute documents.
- **Transforms (0.3):** a transform accepts PDF bytes or a document, declares
  whether validity and semantic equivalence are expected, and returns bytes
  plus a description. Every transform must be validated after application.
- **Callbacks (0.4):** generation only embeds a configured correlation URL.
  The receiver is a separate process with localhost defaults and minimal event
  logging.
- **Targets (0.5):** adapters run an explicitly configured executable with an
  argument list, timeout, bounded output and no shell.
- **Campaigns (0.5):** orchestration isolates failures, records per-test
  results and supports deterministic replay.
- **Reporting (0.6):** reports are built from recorded evidence, not from
  expected behaviour or generated filenames.
