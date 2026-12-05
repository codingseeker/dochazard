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

Useful contributions in the 0.1 phase:

- Bug fixes in the object model, serializer, parser, xref or validator.
- Missing tests and regression tests.
- Documentation corrections.
- Performance and memory improvements that preserve determinism.
- CLI usability and error-message improvements.
- Design review of the planned module and transformation interfaces.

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

## Module contributions (from 0.2 onward)

Read [docs/MODULE_DEVELOPMENT.md](docs/MODULE_DEVELOPMENT.md). A module
contribution must include:

- A stable module ID.
- Complete manifest metadata.
- Deterministic generation.
- Structural validation.
- Tests, including a seeded regression fixture.
- Documentation of expected behaviour and limitations.
- Explicit safety classification and external-interaction requirements.

## Licence

By contributing, you agree that your contribution is licensed under the
project's MIT licence.
