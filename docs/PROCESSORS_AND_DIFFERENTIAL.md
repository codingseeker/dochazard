# Processors and Differential Testing

This document describes the generalized processor layer and the format-aware
differential comparison layer.

## 1. Processor model

A processor is an optional external executable that provides an independent view
of a document. DocHazard does not require processors for inspection. They are
used for compatibility checks, metadata extraction, structural display and
parser-differential studies.

`ProcessorSpec` declares:

- Name, display name and executable.
- Supported formats.
- Supported operations and per-format operation metadata.
- Timeout and output-size limits.
- Version-probe arguments.

`ProcessorOperation` declares:

- Operation name.
- Format that the operation applies to.
- Description and output kind.

`ProcessorResult` records:

- Processor name, operation and format.
- Return code, stdout, stderr and availability.
- Timeout and output-limit status.
- Processor version.
- Metadata and structure maps.
- Error and warning strings.
- Duration.

`NormalizedProcessorResult` is a stable comparison view produced by
`normalise_result`. It classifies the result as `ok`, `unavailable`, `timeout`,
`output-limit` or `error`, and derives status codes and bounded metadata.

## 2. Built-in processors

| Processor | Format | Operations |
|---|---|---|
| `qpdf` | PDF | `check` |
| `pdfinfo` | PDF | `info` |
| `pdftotext` | PDF | `text` |
| `mutool` | PDF | `show` |
| `exiftool` | PNG, JPEG, GIF, WebP, TIFF, BMP | `metadata` |
| `identify` | PNG, JPEG, GIF, WebP, TIFF, BMP | `info`, `metadata` |
| `unzip` | DOCX, PPTX, XLSX, ODT, ODS, ODP, EPUB | `list` |
| `tar` | TAR | `list` |
| `gzip` | GZIP | `info` |
| `file` | all registered formats | `detect` |

All processors are optional. `ProcessorManager.check` uses `shutil.which`
without executing anything. Version probing is explicit and bounded.

## 3. Capability discovery

```python
from dochazard.processors import create_processor_manager

manager = create_processor_manager()
manager.names()
manager.specs_for_format("png")
manager.operations_for("docx")
manager.format_coverage()
manager.capabilities()
```

`capabilities()` returns processor specifications plus a per-format view of
processors and operations.

`compatibility_matrix()` returns availability and operation coverage:

```python
matrix = manager.compatibility_matrix(["pdf", "png", "docx"])
```

Pass `include_versions=True` to probe versions. Version probing is disabled by
default because it invokes each available executable.

## 4. Running processors

```python
result = manager.run("pdfinfo", "artifact.pdf", "info", format_id="pdf")
normalized = manager.normalize("pdfinfo", "artifact.pdf", "info", format_id="pdf")
```

The manager rejects:

- Unknown processor names.
- Operations not supported by the selected processor.
- Formats not supported by the selected processor.

Processors use argument lists only, `shell=False`, a timeout and bounded
captured output. No document content is interpreted as a command.

## 5. Differential comparison

`dochazard.differential` provides format-aware comparisons:

| Function | Comparison |
|---|---|
| `compare_processor_results` | Raw processor result signatures. |
| `compare_metadata` | Arbitrary metadata mappings. |
| `compare_structure_maps` | Arbitrary nested structure mappings. |
| `compare_diagnostics` | Error and warning code sets. |
| `compare_normalised_results` | Complete normalized processor results. |
| `compare_inspection_reports` | Format, detection, validity, metadata, structure, findings and container entries. |
| `compare_structures` | Existing PDF object-level comparison. |

All functions return `DifferentialResult`:

```python
comparison = compare_inspection_reports(left_report, right_report)
comparison.status
comparison.differences
comparison.evidence
comparison.to_dict()
```

Comparing two text or image documents uses inspection reports. Comparing two
parser outputs uses processor results. Comparing two PDF object graphs uses
`compare_structures`.

## 6. Reproducible discrepancy fixtures

Discrepancies can be reproduced from deterministic fixtures and mutations:

```python
from dochazard.differential import compare_inspection_reports
from dochazard.formats import validate_bytes
from dochazard.testing import fixture_for, mutate

source = fixture_for("xml")
changed = mutate(source, "xml-entity", format_id="xml")
left = validate_bytes(source, format_id="xml").report
right = validate_bytes(changed, format_id="xml").report
first = compare_inspection_reports(left, right)
second = compare_inspection_reports(left, right)
assert first.to_dict() == second.to_dict()
```

The same seed, fixture and mutation produce the same bytes, findings and
comparison evidence.

## 7. Version recording

`ProcessorResult.version` records the probed processor version when available.
The version is also exposed through:

- `manager.version(name)`.
- `manager.compatibility_matrix(..., include_versions=True)`.
- `NormalizedProcessorResult.version`.
- Normalized comparison as `version-differs`.

Version probing is best effort. Missing executables, failed probes and empty
output produce `None`.

## 8. Compatibility matrix workflow

1. Build a manager with `create_processor_manager`.
2. Select the formats under study.
3. Generate the matrix with versions enabled if reproducibility requires
   processor versions.
4. Run each supported operation on controlled artifacts.
5. Normalize and compare results.
6. Record the matrix and comparison evidence with the campaign or report.

The matrix is a discovery aid. Availability does not imply that a processor
accepts a particular artifact or that two processors should agree.

## 9. Limitations

- Optional executables are not bundled and may be absent.
- Version output formats vary between tools and distributions.
- Text heuristics for metadata extraction are intentionally conservative.
- Differential disagreement is not automatically a vulnerability.
- Processor capabilities change between tool versions; record versions when
  results matter.
