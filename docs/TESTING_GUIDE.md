# Testing Guide

## Setup

```bash
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[dev]'
```

## Test commands

```bash
pytest
pytest -q
pytest tests/unit
pytest tests/integration
pytest tests/property
pytest tests/regression
pytest -m integration
pytest -m property
```

At the 1.0.0 milestone the suite contains 370 tests, all passing. The count
grows as modules, transformations and safety coverage are extended.

## Quality gates

```bash
ruff check .
ruff format --check .
mypy
pytest
```

The `Makefile` provides shortcuts:

```bash
make test
make lint
make typecheck
make check
```

## Test layout

```
tests/
├── conftest.py                          shared PDF fixtures
├── unit/
│   ├── test_objects.py                  object model
│   ├── test_serializer.py               escaping, numbers, streams, references
│   ├── test_parser.py                   parser and round-trips
│   ├── test_document.py                 offsets, xref, trailer, writes
│   ├── test_loader.py                   classic-xref loading and rejection paths
│   ├── test_validation.py               structural failures and warnings
│   ├── test_generation.py               foundation generator
│   ├── test_streams.py                  content streams
│   ├── test_filesystem.py               atomic writes and discovery
│   ├── test_utils.py                    hashing and identifiers
│   ├── test_config.py                   TOML and environment handling
│   ├── test_logging.py                  text/JSON logging
│   ├── test_modules.py                  registry, metadata, safety, 40 modules
│   ├── test_transformations.py         registry, 19 transforms, levels
│   ├── test_callback.py                 callback client, receiver, store, correlation
│   ├── test_campaign.py                 campaign config, runner, isolation
│   ├── test_processors.py               processor adapter availability and checks
│   ├── test_reports.py                  JSON and Markdown report builders
│   └── test_differential.py            processor and structure comparison
├── integration/
│   ├── test_cli.py                      foundation CLI commands
│   ├── test_generation_pipeline.py      generation + validation + optional pdfinfo
│   ├── test_modules_transformations_cli.py
│   │                                    modules, module generation, transform CLI
│   └── test_campaign_callback_cli.py   callback, campaign, targets, report, differential CLI
├── property/
│   ├── test_properties.py               serialization round-trips and determinism
│   └── test_transformation_properties.py
│                                        seeded pipeline validity and encodings
└── regression/
    ├── test_foundation.py               pinned 0.1 contract
    └── test_v02_v03_contracts.py        pinned module/transformation IDs and levels
```

## What each layer covers

### Unit

- Serialization stability and escaping.
- Serialization options: hex names, literal/hex strings, dictionary ordering
  and pretty spacing.
- Object reference representation.
- Stream length derivation.
- Xref construction and parsing.
- Trailer shape.
- Parser strictness.
- Classic-xref loading and rejection of unsupported PDFs.
- Validation error and warning paths.
- Configuration and logging.
- Safe filesystem behavior.
- Module registry, metadata completeness and selection rules.
- Every module artifact: structural validity, feature validation, module
  marker, distinctness, determinism and seed sensitivity.
- Malformed-feature module classification.
- No network or subprocess activity during generation.
- Transformation registry, manifests, reproducibility, validity classification
  and level pipelines.
- Encoding, whitespace, ordering, renumbering and Flate round-trips.

### Integration

- CLI help/version/doctor.
- Generate to file and directory.
- Overwrite refusal and `--force`.
- Validate file and directory.
- JSON output contracts.
- Deterministic artifact hashes.
- Optional external `pdfinfo` acceptance.
- `modules list/info/categories`.
- Module-aware `generate` with `--module`, `--category`, `--all`, `--exclude`
  and `--list`.
- `transform --list`, level pipelines, explicit transforms, `--no-validate`,
  invalid selection, unloadable input and overwrite refusal.

### Property-based

Hypothesis generates:

- Arbitrary bytes for literal strings and stream payloads.
- Arbitrary byte sequences for PDF names.
- Large integers.
- Random seeds and levels for pipeline validity and determinism.

Properties assert that serialization and encoding round-trip, that safe
pipeline levels remain valid, and that the same seed produces identical output.

### Regression

The regression suite pins:

- The 0.1 foundation contract: header and EOF framing, classic xref object set,
  seed metadata and structural validity.
- The complete set of 40 module IDs in sorted order.
- The complete set of 19 transformation IDs in registry order.
- Level pipeline membership for levels 0-4.
- The validity classification of every transformation.

Add a regression test for every bug discovered.

## Safety tests

The suite includes checks that support the security model:

- Deterministic generation does not introduce random bytes.
- Validation rejects invalid references and stream lengths.
- Existing files are not overwritten without `--force`.
- Output size limits are enforced.
- Generation performs no socket or subprocess activity; the test monkeypatches
  `socket` and `subprocess` entry points to fail.
- External-facing modules default to the reserved `.invalid` domain.
- Malformed transformations are classified as expected-invalid rather than
  reported as successful valid output.
- Callback logging excludes content; network-disabled mode is verifiably
  disabled by the safety tests.
- Processor adapters use argument lists only and never a shell.

## Optional external tools

`test_optional_pdfinfo_accepts_document` skips when `pdfinfo` is absent. When
present, it invokes `pdfinfo` with an argument list, a 10-second timeout and
captured output. It never uses a shell. A manual smoke test can additionally
run `pdfinfo` and `pdftotext` over a generated module directory.

## Adding tests

1. Place pure unit tests under `tests/unit`.
2. Use `tests/conftest.py` for shared fixtures.
3. Mark property tests with `pytest.mark.property`.
4. Mark multi-component tests with `pytest.mark.integration`.
5. Add a regression test for every fixed bug.
6. Prefer explicit byte-level assertions for serialization and xref tests.
7. Do not use real external callback services in the automated suite.
8. Update the pinned module or transformation lists when intentionally adding
   or removing registry entries.

## Interpreting validation results

- `valid=True` means no structural errors were found.
- Warnings do not necessarily make a file invalid.
- A valid document is not automatically safe.
- A parser discrepancy is not automatically a vulnerability.
- `verified-invalid` means validation failed exactly as declared; it is a
  successful test outcome for a malformed transform.

See `SECURITY_MODEL.md` for the evidence vocabulary.
