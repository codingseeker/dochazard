# Release Checklist

This checklist covers the DocHazard 1.0 stable release. Every item must be
completed before tagging a `1.0.0` release.

## Version metadata

- [ ] Package version is `1.0.0` in `pyproject.toml`.
- [ ] Runtime version is `1.0.0` in `dochazard/__init__.py`.
- [ ] Module contract version is `1.0.0`.
- [ ] CLI reports `dochazard 1.0.0`.
- [ ] Changelog contains a `1.0.0` release entry.

## Documentation

- [ ] README status describes the stable release.
- [ ] All docs under `docs/` describe implemented behavior.
- [ ] No documentation is stored as inline code comments or docstrings.
- [ ] No planned capability is documented as available.

## Quality gates

- [ ] `pytest` passes with no failures.
- [ ] `ruff check` passes.
- [ ] `ruff format --check` passes.
- [ ] `mypy` passes with no issues.

## Build and installation

- [ ] Wheel and sdist build successfully.
- [ ] Wheel installs into a clean temporary target on Linux.
- [ ] `dochazard --version`, `doctor`, and smoke commands pass from the clean
      install.

## Functional smoke checks

- [ ] `dochazard --version` reports `1.0.0`.
- [ ] `dochazard doctor` reports the expected module and transformation counts.
- [ ] `dochazard modules list`, `modules info`, `modules categories` work.
- [ ] `dochazard generate --module PDF-ACTION-001` produces a valid artifact.
- [ ] `dochazard validate <artifact>` passes.
- [ ] `dochazard transform <artifact> --level 2` returns `verified-valid`.
- [ ] `dochazard transform <artifact> --level 4` returns `verified-invalid`.
- [ ] `dochazard callback start`, `callback send`, `callback events` work.
- [ ] `dochazard campaign create`, `campaign run`, `campaign report` work.
- [ ] `dochazard targets list`, `targets check` work.
- [ ] `dochazard report --format json` and `--format markdown` work.
- [ ] `dochazard differential --artifact <pdf> --json` works.

## Security

- [ ] Generation and transformation contain no network operations.
- [ ] Generation and transformation invoke no subprocesses.
- [ ] External targets default to reserved `.invalid` hosts.
- [ ] Callback receiver defaults to loopback.
- [ ] Safety tests pass for network and subprocess boundaries.

## Release criteria mapping

| Acceptance criterion | Checklist item |
|---|---|
| Clean installation works on Linux | Build and installation section |
| All documented commands work | Functional smoke checks |
| No placeholder implementations remain in advertised features | Documentation and quality gates |
| All critical tests pass | Quality gates |
| Security boundaries are documented and tested | Security section |
| A new developer can implement a module using the documentation | Documentation section and module development guide |

## Post-release

- [ ] Tag the release.
- [ ] Publish the wheel and sdist.
- [ ] Update the supported versions table in `SECURITY.md`.
