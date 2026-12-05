# Implementation Plan

## Status summary

| Phase | Scope | Status |
|---|---|---|
| 0 | Reference audit and design documents | Complete |
| 0.1 | Foundation: packaging, CLI, config, logging, object model, serializer, generation, validation, tests, docs | **Complete** |
| 0.2 | Core test-case library and module registry | **Complete** |
| 0.3 | Transformation engine | **Complete** |
| 0.4 | External interaction testing, callback infrastructure, SSRF/XML tests | **Complete** |
| 0.5 | Campaign engine and target processor adapters | **Complete** |
| 0.6 | Reporting and parser-differential testing | **Complete** |
| 1.0 | Stable release and full documentation | **Complete** |

## Phase 0 — Audit and design

Deliverables:

- `docs/REFERENCE_AUDIT.md`
- `docs/FEATURE_MATRIX.md`
- `docs/ARCHITECTURE.md`
- `docs/SECURITY_MODEL.md`
- `docs/IMPLEMENTATION_PLAN.md`

Evidence: reference source inspected at commit `2eb05af`; conclusions and
limitations recorded. No reference source or sample collection copied.

## Phase 0.1 — Foundation (complete)

Implemented:

- Python package and `dochazard` console script.
- Typer CLI with `--help`, `--version`, `doctor`, `generate`, `validate`,
  `config show`, `config path`.
- TOML configuration, environment overrides and validation.
- Text/JSON logging with quiet and verbose modes.
- Typed PDF object model.
- Deterministic serializer with name/string escaping, stream lengths and
  indirect objects.
- Classic xref construction and parsing.
- Trailer and deterministic file identifiers.
- Minimal valid PDF generator.
- Structural validator with errors, warnings and SHA-256.
- Atomic output writes, overwrite refusal and size limits.
- Unit, integration, property, regression and CLI tests.
- Initial documentation.

Acceptance evidence:

| Criterion | Evidence |
|---|---|
| `pip install -e .` works | Editable and wheel/sdist installation completed |
| `dochazard --help` works | CLI test and manual smoke test |
| `dochazard --version` works | `dochazard 1.0.0` |
| Generate a valid minimal PDF | `dochazard generate`; validator passes; optional `pdfinfo` integration |
| Validate the generated PDF | `dochazard validate` returns 0 |
| Tests pass | `pytest`, Ruff and mypy pass |
| Deterministic output | Property and regression tests compare repeated bytes |

Known limitations:

- Classic xref only; no xref streams, object streams or incremental updates.
- Validation is structural only and intentionally does not claim safety.
- No encryption or signature handling.
- No cross-platform installer testing beyond Linux.

## Phase 0.2 — Core test-case library (complete)

Implemented:

1. **Module contract.** `modules/manifest.py` defines `ModuleManifest`,
   `ModuleContext`, `ModuleCheck`, `Module`, `ModuleCategory`,
   `SafetyClassification`, `ExternalInteraction`, generator and feature
   validator callables.
2. **Registry.** `modules/registry.py` imports the six category packages,
   registers their `MODULES` tuples, rejects duplicate IDs, and supports
   category filtering, ID selection, `--all`, exclusion and
   required-configuration checks.
3. **Module library.** 40 modules:
   - 8 actions: URI, Launch, Named, GoTo, GoToR, SubmitForm, ImportData and
     page additional actions.
   - 6 annotations: Link, Text, FileAttachment, Widget, appearance streams and
     malformed rectangles.
   - 8 JavaScript: OpenAction, name tree, page, annotation, action chains,
     hexadecimal strings, streams and alternative syntax.
   - 6 forms/XFA: AcroForm text fields, field actions, SubmitForm, XFA,
     field/widget associations and malformed fields.
   - 6 embedded content: EmbeddedFiles trees, attachments, associated files,
     MIME variations, Unicode filenames and malformed filespecs.
   - 6 metadata/XML: XMP streams, namespaces, internal entities, malformed XML,
     character references and namespace inconsistencies.
4. **Generation support.** `generators/builder.py` and
   `generators/helpers.py` provide shared page, annotation, action, name-tree,
   embedded-file, XMP and form assembly.
5. **Feature validation.** `modules/checks.py` and `modules/validation.py`
   combine structural validation with module-specific feature checks and a
   module marker.
6. **CLI.** `dochazard modules list/info/categories` and module-aware
   `generate` options `--list`, `--module`, `--category`, `--all`, `--exclude`
   and `--external-target`.
7. **Safety.** External targets default to reserved `.invalid` hosts.
   Generation performs no network operations and no subprocess execution. The
   four malformed-feature modules produce structurally valid PDFs with
   intentionally malformed feature dictionaries.
8. **Tests and documentation.** Registry, metadata, determinism, distinctness,
   feature-validation, safety and CLI tests; module metadata and usage docs.

Acceptance evidence:

| Criterion | Evidence |
|---|---|
| Modules can be listed and inspected | `modules list/info/categories` and CLI tests |
| Each module generates a distinct artifact | Per-module hashes and distinctness test |
| Generated artifacts pass structural validation | Every module validates structurally and through its feature validator |
| Every module has metadata | Manifest completeness test |
| Every module has tests | Registry loop tests all 40 modules |
| Determinism | Same module and seed produce identical bytes |
| No network or subprocess activity | Monkeypatched socket/subprocess safety test |
| Malformed features remain structural PDFs | Malformed modules validate and are classified |

Known gaps from the original phase sketch:

- There is no separate per-artifact manifest file yet. Command JSON output
  records module metadata, seed, SHA-256 and validation evidence.
- There is no in-document module composition engine. Multiple selected modules
  produce separate artifacts, and reference-collision checks are therefore not
  applicable yet.
- Parser-differential fixtures are deferred to phase 0.6.

## Phase 0.3 — Transformation engine (complete)

Implemented:

- `core/loader.py` loads classic-xref PDFs into a `LoadedPdf` model and rejects
  encrypted files, incremental updates and cross-reference streams.
- `SerializationOptions` supports hexadecimal names, literal or hexadecimal
  strings, preserved/sorted/reversed dictionary order and compact/pretty
  whitespace.
- 19 registered transformations:
  - encoding: `name-encoding-hex`, `string-encoding-hex`,
    `string-encoding-literal`;
  - whitespace: `whitespace-pretty`;
  - structural: `dictionary-order`, `dictionary-order-reverse`,
    `object-order`, `object-order-reverse`, `renumber-objects`;
  - compression: `flate-compression`;
  - identity: `identity`;
  - malformed: `malformed-reference`, `malformed-page-tree`,
    `malformed-dictionary`, `malformed-metadata`, `truncate-document`,
    `malformed-xref-offset`, `malformed-stream-length`, `remove-root`.
- Level pipelines 0-4 with seeded determinism.
- A single serialization pass for document-phase transforms, followed by
  byte-phase transforms.
- Post-transformation structural validation and explicit statuses:
  `verified-valid`, `verified-invalid`, `validity-mismatch` and
  `validation-skipped`.
- `dochazard transform` with `--list`, `--level`, `--transform`, `--seed`,
  `--validate/--no-validate`, `--force`, `--output` and `--json`.
- Unit, property, regression and CLI tests for every transformation, pipeline
  level, determinism and validity classification.

Acceptance evidence:

| Criterion | Evidence |
|---|---|
| Transformations are reproducible | Same input, selection and seed produce identical bytes and SHA-256 |
| Validity claims are verified | Output is validated unless explicitly skipped |
| Invalid transformations are classified | Malformed transforms produce `verified-invalid` |
| Each transformation has a regression test | Contract test pins IDs and classifications for all 19 |
| Safe levels remain valid | Levels 0-3 validate; property tests cover multiple seeds |
| Level 4 is intentionally invalid | Level 4 validates as invalid and exits 0 |

Known limitations:

- Classic xref tables only; the loader rejects encrypted PDFs, incremental
  updates and xref streams.
- No repair of arbitrary malformed input.
- Some readers may repair files DocHazard classifies as structurally invalid.
- Malformed transforms intentionally damage one structural property; they are
  not comprehensive parser fuzzing.

## Phase 0.4 — External interaction testing (complete)

Delivered scope:

- Controlled URI, external resource, remote form and external document tests.
- URL parsing and redirect test structures.
- Local HTTP callback receiver with localhost defaults.
- Unique correlation IDs tied to generated artifacts.
- Minimal event metadata and JSON export.
- Explicit external callback configuration.
- Network-disabled enforcement.
- XML external-entity fixtures using inert controlled endpoints.
- Callback correlation tests.

Acceptance criteria:

- Ordinary generation makes no network requests.
- Local callback testing works and correlates events.
- External targets require explicit configuration.
- No sensitive request bodies are logged by default.
- Network-disabled mode is verifiably disabled.

## Phase 0.5 — Campaign engine (complete)

Delivered scope:

- Campaign schema and validation.
- Deterministic batch generation.
- Module selection, exclusion and composition.
- Processor adapters for `qpdf`, `pdfinfo`, `pdftotext`, `mutool` and
  explicitly configured commands.
- Argument-list subprocess execution without a shell.
- Timeouts, bounded output and resource limits.
- Failure isolation, cancellation and resume where practical.
- Result storage and progress reporting.

Acceptance criteria:

- A campaign runs multiple modules.
- One failure does not corrupt unrelated results.
- Execution is reproducible.
- Resource limits are enforced.
- No arbitrary command from a PDF is executed.

## Phase 0.6 — Reporting and differential testing (complete)

Delivered scope:

- JSON report schema.
- Markdown report with executive summary, scope, coverage, artifacts,
  compatibility, observed behaviour, confirmed interactions, errors, evidence,
  limitations and reproduction steps.
- Processor comparison and structural differences.
- Artifact hashes and evidence references.
- Regression corpus.
- Explicit generated/validated/executed/observed/suspected/confirmed language.

Acceptance criteria:

- Reports come from recorded results.
- Findings distinguish facts from assumptions.
- Discrepancies can be reproduced.
- Hashes are recorded.

## Phase 1.0 — Stable release (complete)

Implemented:

- Complete documentation for installation, usage, architecture, security,
  module development, testing, examples, feature matrix and implementation
  plan.
- Stable CLI commands for doctor, modules, generate, transform, validate, callback,
  campaign, targets, report and differential.
- Module API for declaring new modules and transformations.
- Installation verification on Linux through wheel, sdist and clean target
  installs.
- Security review and safety tests for generation, transformation, callbacks,
  campaigns, processors and reporting.
- Full automated test suite.
- Example campaigns and release checklist in the documentation.
- GitHub-ready repository metadata.

Acceptance criteria:

- Clean installation works on Linux. (Verified by wheel install into a clean
  temporary target and CLI smoke tests.)
- All documented commands work. (Verified by CLI smoke tests and integration
  tests.)
- No advertised feature is a placeholder. (No placeholder implementations remain;
  tests cover advertised behavior.)
- Critical tests pass. (`pytest`, Ruff and mypy pass.)
- Security boundaries are documented and tested. (Safety model, safety tests and
  regression coverage.)
- A new developer can implement a module from the documentation. (See
  `docs/MODULE_DEVELOPMENT.md`.)

## Engineering risks and controls

| Risk | Control |
|---|---|
| Malformed artifacts crash external parsers | Isolated processing, timeouts, output limits, no auto-open |
| Generated content leaks into the wrong environment | Explicit output directory, hashes, warnings |
| Network access during generation | No network code in generation or transformation; safety test blocks sockets |
| Shell injection in processor adapters | Argument lists only; `shell=False`; no PDF-derived commands |
| Callback data collection overreach | Localhost default, minimal metadata, body logging off |
| Validity claims become exploitation claims | Evidence vocabulary and separate observation records |
| Feature-count inflation | Each phase requires tests and documentation before completion |

## Next phase

Phase 1.0 is complete. Future hardening work may include campaign scaling,
bounded memory use, release metadata automation and additional evidence tooling.
The delivered scope is closed; new capabilities require a new phase plan.
