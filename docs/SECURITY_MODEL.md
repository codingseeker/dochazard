# Security Model

## 1. Purpose and authorization

DocHazard is an offensive security testing framework for PDF readers,
renderers, converters, upload services and document-processing pipelines. It is
intended only for systems and documents the operator owns or has explicit
permission to test.

The project does not grant authorization. Users are responsible for scope,
rules of engagement, data handling and local law.

## 2. Threat model

Assets:

- The operator's workstation and local files.
- Target readers, converters and processing services.
- Test infrastructure and callback endpoints.
- Evidence collected during an assessment.

Adversaries and hazards:

- Malicious or malformed documents opened by a target outside DocHazard.
- Accidental network calls during generation or testing.
- Unintended overwrite of user files.
- Path traversal or unsafe filenames.
- Resource exhaustion from huge documents or unbounded subprocesses.
- Misinterpretation of a generated artifact or parser acceptance as a
  confirmed vulnerability.
- Future callback data containing sensitive request content.

Trust boundaries:

- DocHazard itself is trusted code run by the operator.
- Generated artifacts are untrusted inputs to third-party readers.
- Configured callback endpoints and target executables are outside the trust
  boundary and require explicit authorization.
- Campaign reports may contain sensitive evidence and must be stored
  accordingly.

## 3. Non-goals and excluded capabilities

DocHazard deliberately does not implement:

- Credential harvesting, interception or replay.
- Arbitrary operating-system command execution.
- Persistence, stealth or defence-evasion as design goals.
- Unrestricted local-file access or data extraction.
- Automated scanning of arbitrary internal networks.
- Automatic access to cloud metadata services.
- Automatic opening or execution of generated PDFs.
- Network operations without explicit configuration.

These exclusions apply to generated payloads as well as to the framework. A
future module must not reintroduce them through a back door.

## 4. Version 0.1 behaviour

### Generation

- Generation is local and deterministic.
- No network client is imported or invoked.
- No generated document is opened, rendered or executed.
- The only output is a PDF file written to the configured path.
- The foundation document contains text, font, page-tree and metadata objects.
  It contains no JavaScript, actions, attachments or external references.

### Validation

- Validation reads bytes and parses PDF syntax.
- It does not resolve URIs, fetch resources, execute JavaScript or invoke a PDF
  reader.
- It enforces `max_artifact_bytes` before reading a file for validation.
- It returns structured evidence instead of a vulnerability verdict.

### Doctor

- `doctor` checks the Python version, package, output path writability,
  configuration and presence of optional tools.
- Optional tool detection uses `shutil.which`, which searches `PATH` but does
  not execute the tools.

### Subprocesses

- Runtime code in 0.1 does not invoke external subprocesses.
- The optional integration test invokes `pdfinfo` with an argument list only
  when the executable is present. It is a development test, not a runtime
  capability.

### Network

- Runtime code in 0.1 contains no network operations.
- `network_enabled` is recorded in configuration for future phases, but it does
  not enable network code because none exists.
- The test suite does not perform network requests.

## 5. Safety properties and evidence

| Property | 0.1 evidence |
|---|---|
| No network requests during generation | No network imports/code in `dochazard`; generation tests run offline |
| Generated documents are not opened | Code writes bytes only; no renderer or opener is called |
| No shell interpolation | No runtime subprocess calls; no `shell=True` anywhere |
| Overwrite protection | `write_bytes` refuses existing files unless `force=True`; tested |
| Output size limits | `max_artifact_bytes` enforced before write/read; tested |
| Deterministic output | Same `DocumentSpec` produces identical bytes; property test |
| Reference integrity | Validator resolves all references; invalid-reference test |
| Stream length integrity | Serializer derives length; parser rejects wrong framing; tested |
| Path handling | Explicit path resolution, directory creation and directory rejection; tested |
| Callback logging excludes content | Not applicable in 0.1 (no callback subsystem) |
| Network-disabled mode is genuinely disabled | No network code exists in 0.1 |

## 6. Generated artifacts

Even in 0.1, treat generated artifacts as test data:

- Store them in a dedicated output directory.
- Do not distribute them as benign documents.
- Record their SHA-256 before and after transfer.
- Do not open them in a privileged environment without a controlled test plan.
- Do not assume that a valid structural result means the content is harmless.

Later phases will add active features (URIs, JavaScript markers, attachments
and callback references). Those artifacts will require stronger handling and
explicit target scoping.

## 7. Callback subsystem requirements (planned)

When implemented, the callback subsystem must:

- Default to a localhost-only receiver.
- Require explicit configuration for an external callback service.
- Use a unique correlation identifier per generated test.
- Store timestamps and minimal request metadata.
- Exclude request bodies and credentials by default.
- Separate generated expectations from observed events.
- Support a no-network mode that is verifiably disabled.
- Never scan or probe networks automatically.

## 8. Reporting integrity

Reports must distinguish:

- **Generated:** the artifact exists and has a hash.
- **Validated:** structural checks passed or failed.
- **Executed:** an explicitly configured processor was invoked.
- **Observed:** a callback event was received.
- **Suspected:** an interpretation that needs confirmation.
- **Confirmed:** supported by reproducible evidence.

A generated file, a parser acceptance, or a parser discrepancy is not by itself
a vulnerability. Reports must not claim otherwise.

## 9. Vulnerability disclosure

Security issues in DocHazard itself should be reported privately to the
maintainers rather than opened as public exploit details. See
[SECURITY.md](../SECURITY.md).
