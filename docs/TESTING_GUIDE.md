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

At the 0.1.0 foundation milestone the suite contains 175 tests, all passing.

## Quality gates

```bash
ruff check .
ruff format --check .
mypy dochazard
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
├── conftest.py                     shared PDF fixtures
├── unit/
│   ├── test_objects.py             object model
│   ├── test_serializer.py          escaping, numbers, streams, references
│   ├── test_parser.py              parser and round-trips
│   ├── test_document.py            offsets, xref, trailer, writes
│   ├── test_validation.py          structural failures and warnings
│   ├── test_generation.py          foundation generator
│   ├── test_streams.py             content streams
│   ├── test_filesystem.py          atomic writes and discovery
│   ├── test_utils.py               hashing and identifiers
│   ├── test_config.py              TOML and environment handling
│   └── test_logging.py             text/JSON logging
├── integration/
│   ├── test_cli.py                 end-to-end CLI commands
│   └── test_generation_pipeline.py generation + validation + optional pdfinfo
├── property/
│   └── test_properties.py          Hypothesis round-trips and determinism
└── regression/
    └── test_foundation.py          pinned 0.1 contract
```

## What each layer covers

### Unit

- Serialization stability and escaping.
- Object reference representation.
- Stream length derivation.
- Xref construction and parsing.
- Trailer shape.
- Parser strictness.
- Validation error and warning paths.
- Configuration and logging.
- Safe filesystem behaviour.

### Integration

- CLI help/version/doctor.
- Generate to file and directory.
- Overwrite refusal and `--force`.
- Validate file and directory.
- JSON output contracts.
- Deterministic artifact hashes.
- Optional external `pdfinfo` acceptance.

### Property-based

Hypothesis generates:

- Arbitrary bytes for literal strings and stream payloads.
- Arbitrary byte sequences for PDF names.
- Large integers.
- Random seeds, titles and body text for determinism checks.

Properties assert that serialization round-trips and that generation is
reproducible.

### Regression

The regression suite pins the 0.1 contract:

- Header and EOF framing.
- Classic xref object set.
- Seed metadata.
- Structural validity.

Add a regression test for every bug discovered.

## Safety tests

The suite includes checks that support the security model:

- Deterministic generation does not introduce random bytes.
- Validation rejects invalid references and stream lengths.
- Existing files are not overwritten without `--force`.
- Output size limits are enforced.
- The runtime package contains no network or subprocess execution code.
- Callback logging is not applicable in 0.1; it becomes a required test area in
  phase 0.4.

## Optional external tools

`test_optional_pdfinfo_accepts_document` skips when `pdfinfo` is absent. When
present, it invokes `pdfinfo` with an argument list, a 10-second timeout and
captured output. It never uses a shell.

## Adding tests

1. Place pure unit tests under `tests/unit`.
2. Use `tests/conftest.py` for shared fixtures.
3. Mark property tests with `pytest.mark.property`.
4. Mark multi-component tests with `pytest.mark.integration`.
5. Add a regression test for every fixed bug.
6. Prefer explicit byte-level assertions for serialization and xref tests.
7. Do not use real external callback services in the automated suite.

## Interpreting validation results

- `valid=True` means no structural errors were found.
- Warnings do not necessarily make a file invalid.
- A valid document is not automatically safe.
- A parser discrepancy is not automatically a vulnerability.

See `SECURITY_MODEL.md` for the evidence vocabulary.
