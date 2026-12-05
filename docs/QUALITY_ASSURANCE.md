# Quality Assurance

## Automated checks

- `ruff check dochazard tests`
- `ruff format --check dochazard tests`
- `mypy`
- `pytest -q`

## Test coverage areas

- Unit tests for format adapters, registry, detection, limits, and shared models.
- Integration tests for every supported format fixture and malformed truncation handling.
- Property-based parser/generation tests with Hypothesis.
- Malformed-input regression corpus covering representative mutations per format.
- Deterministic generation and mutation tests.
- Resource-limit tests for payload size and decompression bounds.
- Safety tests for no network access during local generation/inspection and shell-free processor execution.
- Static source guard for auto-open APIs.

## CI

GitHub Actions workflow `.github/workflows/ci.yml` runs on Python 3.12, 3.13, and 3.14:

- install dev dependencies
- ruff lint and format check
- mypy
- pytest
- build sdist and wheel
- twine check

A separate security job runs `pip-audit`.
