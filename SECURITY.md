# Security Policy

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | Yes |
| 0.6.x | Superseded |
| earlier | Superseded |

## Reporting a vulnerability in DocHazard

Report security issues privately through the repository's GitHub security
advisory feature or by contacting the maintainers directly. Do not open a
public issue containing exploit details, credentials or sensitive evidence.

Please include:

- Affected version and commit.
- Operating system and Python version.
- Reproduction steps or a minimal proof of concept.
- Impact and prerequisites.
- Whether the issue affects generation, transformation, validation,
  configuration, CLI or future components.
- Any suggested fix.

The maintainers will acknowledge the report, investigate, and coordinate a
fix and disclosure.

## Scope

In scope:

- Unsafe file writes or overwrite behaviour.
- Path traversal or symlink issues.
- Unexpected network access.
- Unsafe subprocess execution.
- Resource exhaustion in shipped runtime code.
- Parser or serializer bugs that produce dangerously incorrect output.
- Safety-boundary violations.
- Credential or sensitive-data leakage in logs, manifests or reports.

Out of scope:

- Vulnerabilities in third-party PDF readers or converters.
- The intended behaviour of authorized test documents against a target.
- Reports that a generated test document triggers a callback in a target.
- Issues requiring the operator to ignore documented safety warnings.

## Using DocHazard safely

- Test only systems you own or have explicit permission to test.
- Do not open generated artifacts automatically.
- Keep a dedicated output directory.
- Treat artifacts, manifests and reports as sensitive test data.
- Do not use the tool for credential theft, arbitrary command execution,
  persistence, stealth or unrestricted data extraction.
- Version 1.0 performs no network operations and invokes no subprocesses.
  Callback and target components require explicit configuration and local
  loopback defaults.
- Malformed transformation outputs are intentionally invalid; process them only
  in an isolated environment.

## Security design documents

- [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- [docs/TESTING_GUIDE.md](docs/TESTING_GUIDE.md)
