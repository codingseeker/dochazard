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

## 4. Version 1.0 behaviour

### Generation

- Generation is local and deterministic.
- No network client is imported or invoked.
- No generated document is opened, rendered or executed.
- The foundation document contains text, font, page-tree and metadata objects.
- Module artifacts add the feature named by their manifest: actions,
  annotations, JavaScript markers, forms, embedded files or XMP metadata.
- External-facing modules default to reserved `.invalid` hosts. A different
  target is only embedded when the operator supplies `--external-target`.
- Generation records module metadata, seed, SHA-256 and validation evidence in
  command output.

### Transformation

- Transformation loads bytes with a classic-xref parser and serializes them
  again without opening the document.
- No transformation resolves a URI, fetches a resource, executes JavaScript or
  invokes a PDF reader.
- Document-phase transforms change serialization options, ordering or object
  numbers. Byte-phase transforms operate on serialized bytes.
- Seeded transforms use a local `random.Random` instance.
- The output is structurally validated by default and classified as
  `verified-valid`, `verified-invalid`, `validity-mismatch` or
  `validation-skipped`.
- Level 4 and the malformed transformations deliberately produce structurally
  invalid output. This is labelled, not hidden.

### Validation

- Validation reads bytes and parses PDF syntax.
- It does not resolve URIs, fetch resources, execute JavaScript or invoke a PDF
  reader.
- It enforces `max_artifact_bytes` before reading a file for validation.
- It returns structured evidence instead of a vulnerability verdict.

### Doctor

- `doctor` checks the Python version, package, output path writability,
  configuration, module count, transformation count and presence of optional
  tools.
- Optional tool detection uses `shutil.which`, which searches `PATH` but does
  not execute the tools.

### Subprocesses

- Runtime code in 1.0 does not invoke external subprocesses.
- The optional integration test invokes `pdfinfo` with an argument list only
  when the executable is present. It is a development test, not a runtime
  capability.

### Network

- Runtime code in 1.0 contains no network operations.
- `network_enabled` is recorded in configuration and enforced by the controlled
  callback client; generation and transformation never perform network activity.
- External targets are inert strings in the document. No request is made during
  generation or transformation.
- The test suite does not perform network requests and monkeypatches socket and
  subprocess entry points to fail during module generation.

## 5. Safety properties and evidence

| Property | 1.0 evidence |
|---|---|
| No network requests during generation or transformation | No network imports or code in `dochazard`; safety test monkeypatches sockets and subprocesses |
| Generated documents are not opened | Code writes bytes only; no renderer or opener is called |
| No shell interpolation | No runtime subprocess calls; no `shell=True` anywhere |
| Overwrite protection | `write_bytes` refuses existing files unless `force=True`; tested |
| Output size limits | `max_artifact_bytes` enforced before write/read; tested |
| Deterministic output | Same `DocumentSpec` or module and seed produce identical bytes; property and regression tests |
| Transformation determinism | Same input, selection and seed produce identical bytes; tested per transformation |
| Reference integrity | Validator resolves all references; invalid-reference test |
| Stream length integrity | Serializer derives length; parser rejects wrong framing; tested |
| Path handling | Explicit path resolution, directory creation and directory rejection; tested |
| External targets use reserved defaults | `.invalid` hosts; tested |
| Module features are present | Per-module feature validators; all 40 modules tested |
| Malformed features remain structural PDFs | Four classified modules validate structurally and by feature |
| Invalid transformations are labelled | Malformed transforms produce `verified-invalid`; tested |
| Callback logging excludes content | Received events store minimal metadata only; no bodies or credentials |
| Network-disabled mode is genuinely disabled | No network code exists in 1.0; safety test blocks sockets |

## 6. Generated artifacts

Treat generated artifacts as test data:

- Store them in a dedicated output directory.
- Do not distribute them as benign documents.
- Record their SHA-256 before and after transfer.
- Do not open them in a privileged environment without a controlled test plan.
- Do not assume that a valid structural result means the content is harmless.
- Treat malformed transformation output as intentionally invalid and process it
  only in isolation.

Version 1.0 artifacts can contain active features: URIs, Launch actions,
JavaScript markers, form actions, attachments and XMP metadata. These require
explicit target scoping and stronger handling than the foundation document.
No artifact opens, contacts or executes anything by itself; a reader or
processor decides what to do when the document is used.

## 7. Callback subsystem (implemented in 1.0)

The implemented callback subsystem provides:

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
