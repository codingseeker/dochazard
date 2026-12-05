# Contributing to DocHazard

Thanks for helping build DocHazard. This project is an offensive security
testing framework, so contributions must preserve the authorization and safety
boundaries in [SECURITY.md](SECURITY.md) and
[docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md).

## Development setup

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[dev]'
```

Run the full check before opening a pull request:

```bash
make check
```

or directly:

```bash
ruff check .
ruff format --check .
mypy dochazard
pytest
```

## What to contribute

Useful contributions in the 0.3 phase:

- Bug fixes in the object model, serializer, parser, loader, xref, validator,
  module library or transformation engine.
- Missing tests and regression tests.
- Documentation corrections.
- Performance and memory improvements that preserve determinism.
- CLI usability and error-message improvements.
- New modules with complete metadata and validation.
- New transformations with declared requirements, guarantees and tests.
- Design review of callback, campaign and reporting interfaces.

Please do not add:

- Credential theft, replay or interception.
- Arbitrary command execution.
- Persistence or stealth mechanisms.
- Uncontrolled local-file or network access.
- Copied payload collections without a compatible licence.
- Placeholder modules that only print success.

## Coding guidelines

- Python 3.12+ with type hints.
- Standard library first; justify any new dependency.
- Keep core PDF code deterministic.
- Use `PdfDocument` and the object model rather than raw string concatenation.
- Use `write_bytes` or `document.write` rather than direct file writes.
- Never use `shell=True` or build command strings from document content.
- Never open or render generated PDFs in runtime code.
- Add tests for success, failure and boundary cases.
- Keep documentation accurate: do not describe planned features as shipped.

## Commit and pull request checklist

- [ ] Tests added or updated.
- [ ] `ruff check .` passes.
- [ ] `ruff format --check .` passes.
- [ ] `mypy dochazard` passes.
- [ ] `pytest` passes.
- [ ] No generated artifacts or secrets committed.
- [ ] Security implications considered.
- [ ] Documentation updated.
- [ ] Changelog updated for user-visible changes.

## Module and transformation contributions

Read [docs/MODULE_DEVELOPMENT.md](docs/MODULE_DEVELOPMENT.md). A module
contribution must include:

- A stable module ID.
- Complete manifest metadata.
- Deterministic generation.
- Structural validation.
- Feature validation with the module marker.
- Tests, including a seeded regression fixture.
- Documentation of expected behavior and limitations.
- Explicit safety classification and external-interaction requirements.

A transformation contribution must include:

- A stable transformation ID and complete manifest.
- Declared level, phase, input requirements, output guarantees and expected
  validity.
- Deterministic behavior for a fixed seed.
- A regression test pinning its classification.
- A pipeline-level placement if it belongs in a level.

## Licence

By contributing, you agree that your contribution is licensed under the
project's MIT licence.
