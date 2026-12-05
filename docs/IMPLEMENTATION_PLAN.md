# Implementation Plan

## Status summary

| Phase | Scope | Status |
|---|---|---|
| 0 | Reference audit and design documents | Complete for 0.1 foundation |
| 0.1 | Foundation: packaging, CLI, config, logging, object model, serializer, generation, validation, tests, docs | **Complete** |
| 0.2 | Core test-case library and module registry | Planned |
| 0.3 | Transformation engine | Planned |
| 0.4 | External interaction testing, callback infrastructure, SSRF/XML tests | Planned |
| 0.5 | Campaign engine and target processor adapters | Planned |
| 0.6 | Reporting and parser-differential testing | Planned |
| 1.0 | Stable release and full documentation | Planned |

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
| `pip install -e .` works | Editable install completed in a fresh virtual environment |
| `dochazard --help` works | CLI test and manual smoke test |
| `dochazard --version` works | `dochazard 0.1.0` |
| Generate a valid minimal PDF | `dochazard generate`; validator passes; optional `pdfinfo` integration |
| Validate the generated PDF | `dochazard validate` returns 0 |
| Tests pass | `pytest`, Ruff and mypy pass at the time of writing |
| Deterministic output | Property test and regression test compare repeated bytes |

Known limitations:

- Classic xref only; no xref streams, object streams or incremental updates.
- One foundation generator only; no security modules yet.
- No transformations, callbacks, campaigns, targets or reports.
- Validation is structural only and intentionally does not claim safety.
- No encryption or signature handling.
- No cross-platform installer testing beyond Linux.

## Phase 0.2 — Core test-case library

Planned work:

1. Implement `modules/registry.py` and `modules/manifest.py`.
2. Define a module contract with:
   - stable ID (for example `PDF-ACTION-001`);
   - name, description and rationale;
   - category and target feature;
   - parameters and required configuration;
   - safety classification;
   - external-interaction requirements;
   - generation function;
   - validation function;
   - expected document and security behaviour.
3. Implement modules for:
   - actions (URI, Launch, GoTo, GoToR, SubmitForm, ImportData, JavaScript,
     OpenAction, additional actions, named actions);
   - JavaScript placements and harmless proof-of-execution markers;
   - annotations, widgets and appearance streams;
   - AcroForm and XFA structures;
   - metadata/XMP and XML packets;
   - embedded files and file specifications;
   - controlled malformed structures;
   - parser-differential fixtures.
4. Add `dochazard modules list/info` and `dochazard generate --module/--category`.
5. Require every module to have metadata and tests.
6. Emit an artifact manifest with IDs, versions, parameters, seed, hashes,
   validation results and expected behaviour.
7. Add module composition with collision checks and reference preservation.

Acceptance criteria:

- Modules can be listed and inspected.
- Individual modules generate distinct, manifest-backed artifacts.
- Generated artifacts pass the appropriate structural validation.
- Incompatible payloads are rejected.
- Every module has tests and documentation.

## Phase 0.3 — Transformation engine

Planned work:

- Name/string/hex/whitespace variations.
- Object and dictionary ordering variants.
- Stream compression.
- Deterministic seeded randomization.
- Valid structural alternatives and controlled malformed variants.
- Transform pipeline with declared input requirements, output guarantees,
  semantic-equivalence expectations, reversibility and validation.
- Levels 0-4 with accurate documentation.
- Validation after every transformation.
- Regression tests for each transformation.

Acceptance criteria:

- Transformations are reproducible.
- Validity claims are verified, not assumed.
- Invalid transformations are classified.
- Each transformation has a regression test.

## Phase 0.4 — External interaction testing

Planned work:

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

## Phase 0.5 — Campaign engine

Planned work:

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

## Phase 0.6 — Reporting and differential testing

Planned work:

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

## Phase 1.0 — Stable release

Planned work:

- Complete documentation and examples.
- Stable CLI and module API.
- Installation verification on Linux.
- Security review.
- Full automated test suite and performance checks.
- Example campaigns and release checklist.
- GitHub-ready repository metadata.

Acceptance criteria:

- Clean installation works on Linux.
- All documented commands work.
- No advertised feature is a placeholder.
- Critical tests pass.
- Security boundaries are documented and tested.
- A new developer can implement a module from the documentation.

## Engineering risks and controls

| Risk | Control |
|---|---|
| Malformed artifacts crash external parsers | Isolated subprocesses, timeouts, output limits, no auto-open |
| Generated content leaks into the wrong environment | Explicit output directory, hashes, manifests, warnings |
| Network access during generation | No network code in generation; tests assert offline behaviour |
| Shell injection in processor adapters | Argument lists only; `shell=False`; no PDF-derived commands |
| Callback data collection overreach | Localhost default, minimal metadata, body logging off |
| Validity claims become exploitation claims | Evidence vocabulary and separate observation records |
| Feature-count inflation | Each phase requires tests and documentation before completion |

## Next phase

Start 0.2 with the module registry and manifest, then implement the first
narrow category (actions) end-to-end before expanding the library. Keep the
generation/execution separation intact.
