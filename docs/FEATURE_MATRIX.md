# Feature Matrix

Comparison of the reference `malicious-pdf` project (audited commit
`2eb05af`) with DocHazard 0.3.0.

Classifications:

- **Reusable concept** — the idea is useful and can be reimplemented.
- **Existing, needs improvement** — present in the reference but inadequate for
  DocHazard's requirements.
- **Missing, required** — not present in the reference and required here.
- **Future extension** — planned after the current phase.
- **Intentionally excluded** — outside DocHazard's safety boundary.

| Capability | Reference | DocHazard 0.3 | Classification |
|---|---|---|---|
| Installable package and console entry point | Single script | `pyproject.toml`, `dochazard` package, `dochazard` script | Missing, required — implemented |
| CLI bootstrap | `argparse`, one positional host | Typer CLI with help, version, exit codes, global flags | Existing, needs improvement — implemented |
| Configuration file | None | TOML file, environment overrides, `config show/path` | Missing, required — implemented |
| Structured logging | `print()` only | Text/JSON logging, quiet/verbose modes | Missing, required — implemented |
| PDF object model | String literals | Explicit typed objects for null/bool/number/string/name/array/dict/stream/ref | Missing, required — implemented |
| Deterministic serializer | Manual string templates | Deterministic serializer with escaping, length calculation and serialization options | Missing, required — implemented |
| Name/string escaping | Ad-hoc + obfuscation rewrite | Canonical, literal, hex and hexadecimal-name encodings | Existing, needs improvement — implemented |
| Indirect references | Manual | `PdfReference`, object table, reference checks | Missing, required — implemented |
| Stream lengths | Often hard-coded | Derived from payload; parser verifies framing | Existing, needs improvement — implemented |
| Classic xref table | Manual, often inconsistent | Constructed from computed offsets; parsed for validation | Existing, needs improvement — implemented |
| Cross-reference streams | Not implemented | Not implemented | Future extension |
| Incremental updates | Not implemented | Not implemented | Future extension |
| Trailer and file ID | Manual/inconsistent | Deterministic trailer, `/Root`, `/Info`, `/ID` | Missing, required — implemented |
| Minimal valid PDF generation | Present, mixed validity | Deterministic one-page document | Existing, needs improvement — implemented |
| Structural validation | None | Header/EOF/xref/offsets/refs/streams/trailer/page-tree checks | Missing, required — implemented |
| Artifact SHA-256 | None | SHA-256 in validation, generation and transformation results | Missing, required — implemented |
| Safe atomic writes | Plain `open(...)` | Temp file + atomic link/replace, overwrite refusal | Missing, required — implemented |
| Output size limit | None | Configurable `max_artifact_bytes` | Missing, required — implemented |
| Automated tests | None found | Unit, integration, property, regression and CLI tests | Missing, required — implemented |
| Property-based tests | None | Hypothesis tests for serialization, encodings and determinism | Missing, required — implemented |
| Module registry and IDs | Flat function list | Declarative registry with categories, selection, exclusion and metadata | Future extension — implemented in 0.2 |
| Action test modules | Broad coverage | 8 action modules | Reusable concept — implemented in 0.2 |
| JavaScript structure modules | Broad coverage | 8 JavaScript modules | Reusable concept — implemented in 0.2 |
| Annotation/widget modules | Broad coverage | 6 annotation modules including appearance streams | Reusable concept — implemented in 0.2 |
| Forms and XFA modules | Broad coverage | 6 form/XFA modules | Reusable concept — implemented in 0.2 |
| Metadata/XML modules | Broad coverage | 6 metadata/XML modules | Reusable concept — implemented in 0.2 |
| Embedded content modules | Present | 6 embedded-content modules | Reusable concept — implemented in 0.2 |
| Malformed-feature modules | Present, mixed validity | 4 structurally valid modules with intentionally malformed feature dictionaries | Reusable concept — implemented in 0.2 |
| Per-module metadata | None | Complete manifests with safety and external-interaction classification | Future extension — implemented in 0.2 |
| Module feature validation | None | Structural plus feature checks for every module | Missing, required — implemented in 0.2 |
| Module composition | None | Selection of multiple modules as separate artifacts; no in-document composition | Future extension |
| Payload manifest per artifact | None | JSON command output records metadata, seed, hash and validation, but no separate per-artifact manifest file | Future extension (0.4) |
| Transformation pipeline | Integer obfuscation levels | 19 transformations with levels 0-4 and documented expectations | Existing, needs improvement — implemented in 0.3 |
| Seeded deterministic randomization | Global `random` | Seeded `random.Random` instances for object ordering and renumbering | Existing, needs improvement — implemented in 0.3 |
| Transformation validation | None | Every transformed output is validated and classified by default | Future extension — implemented in 0.3 |
| Explicit invalid transformations | Ad-hoc | 8 malformed transforms with `invalid` expectations | Missing, required — implemented in 0.3 |
| Local callback receiver | None | Not implemented | Missing, required (0.4) |
| Correlation IDs | None | Not implemented | Missing, required (0.4) |
| Callback event export | None | Not implemented | Missing, required (0.4) |
| Network-disabled mode | Implicit (no network code) | No network code; config flag recorded | Existing, needs improvement (0.4 for enforcement/tests) |
| SSRF-oriented test cases | Present | Not implemented | Reusable concept (0.4) |
| XML parser tests | Present | XMP/XML structure modules; no external-entity fixtures yet | Reusable concept (0.4) |
| Campaign engine | None | Not implemented | Missing, required (0.5) |
| Processor adapters | None | Not implemented | Missing, required (0.5) |
| Timeouts and bounded subprocess output | None | Not implemented | Missing, required (0.5) |
| JSON report | None | Not implemented (CLI JSON is command output, not a campaign report) | Future extension (0.6) |
| Markdown report | None | Not implemented | Future extension (0.6) |
| Parser differential comparison | None | Not implemented | Future extension (0.6) |
| Evidence terminology | None | Validation results separate generation status from structural evidence | Missing, required — foundation implemented |
| Credential harvesting/replay | Present in some samples | Excluded | Intentionally excluded |
| Arbitrary command execution | Present in some samples | Excluded | Intentionally excluded |
| Persistence/stealth | Not a stated goal, some payloads imply it | Excluded | Intentionally excluded |
| Automatic document opening | No | No | Intentionally excluded |
| Unrestricted network scanning | No | No | Intentionally excluded |
| Automatic cloud-metadata access | No | No | Intentionally excluded |

## Notes

- "Implemented" in the DocHazard column means the capability exists in 0.3.0
  and has test evidence.
- The reference's breadth is a source of ideas, not a compatibility target.
- DocHazard must not expose a capability as available until it has an
  implementation, documentation and tests.
- Modules are generated as separate artifacts. There is no in-document module
  composition engine yet.
