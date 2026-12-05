# Reference Repository Audit

**Reference:** `jonaslejon/malicious-pdf`  
**Audited commit:** `2eb05aff309ee78fd163f9e705b63414417d887f` (2026-11-27)  
**Reference version string in source:** `1.1.0`  
**Audit date:** 2026-12-05  
**Method:** source inspection of `malicious-pdf.py`, `README.md`, `requirements.txt`, `LICENSE`, and the repository file listing.

## 1. Scope of the audit

The reference project is a single-purpose generator for PDF test files that
"phone home" to an operator-supplied callback endpoint. The audit examined:

- CLI and configuration behaviour.
- PDF construction and serialization.
- Test-case organization and metadata.
- Feature categories and callback mechanisms.
- Obfuscation and stream handling.
- Validation and safety controls.
- Documentation, licensing and test coverage.

This audit does not validate the exploitability of any sample. A generated
sample is a test artifact, not proof of a vulnerability.

## 2. Repository inventory

| Item | Observation |
|---|---|
| Main implementation | `malicious-pdf.py`, 4,674 lines |
| Architecture | One monolithic script; no package or module boundaries |
| Generator functions | 72 functions named `create_malpdf*` |
| Documented output | README advertises 72 PDF files plus one SVG |
| Runtime dependency | `validators` only (`requirements.txt`) |
| CLI framework | `argparse` |
| Tests | No unit/integration/property test suite found in repository listing |
| Documentation | README plus one image under `docs/` |
| License | BSD 2-Clause |
| Callback receiver | Not included; the operator supplies Burp Collaborator, Interactsh or similar |

The README claims coverage of phone-home callbacks, SSRF, XSS, XXE, NTLM
credential theft, data exfiltration, and evasion of static analysis. The code
contains corresponding mechanisms, but several samples are intentionally
malformed or viewer-specific. They must not be treated as universally valid
PDFs.

## 3. CLI and configuration

The CLI accepts:

```text
python3 malicious-pdf.py <callback-url>
  --output-dir DIR
  --no-credit
  --obfuscate {0,1,2,3,4}
  --version
```

Observations:

- Input is a single host/callback URL plus output directory.
- `--no-credit` suppresses attribution metadata.
- Obfuscation is a single integer level, not a composable transformation
  pipeline.
- There is no module selection, category filtering, campaign file, seed,
  target-processor configuration, structured result output, or report command.
- The output filenames are positional (`test1.pdf`, `test2.pdf`, ...), which
  makes stable correlation with metadata difficult.
- The callback endpoint is embedded directly into generated documents. There
  is no local receiver, correlation-ID model or event store.
- No network-disabled mode exists because generation itself does not make
  requests; the documents are expected to trigger requests when later opened
  by a target.

## 4. PDF construction and serialization

The project builds PDFs primarily by writing large Python string literals,
sometimes with interpolated callback URLs.

Strengths:

- The raw approach makes unusual and deliberately malformed structures easy to
  express.
- It covers many PDF features without a large dependency footprint.
- The obfuscation stage can rewrite names, strings, JavaScript and streams.

Limitations relevant to DocHazard:

- No internal PDF object model. Object references, escaping, stream lengths and
  xref offsets are authored manually.
- Many templates contain inconsistent xref tables or trailers, duplicate
  `trailer` sections, or deliberately incorrect offsets. Some are intentionally
  malformed test cases; others appear to rely on reader repair behaviour.
- String interpolation can inject unescaped parentheses or syntax into PDF
  objects. The repository contains tests that intentionally exercise this, but
  it is not a safe general construction mechanism.
- Stream lengths are often hard-coded rather than derived from payload bytes.
- Obfuscation uses the global `random` module, so output is not reproducible
  unless random state is controlled externally.
- No deterministic document identifier, manifest, artifact hash or validation
  result is emitted.
- No classic/xref-stream abstraction or incremental-update support.
- No separation between valid-document and malformed-document generation.

## 5. Test-case library

The 72 generator functions are organized as a flat collection rather than a
registry of modules with metadata. The `main()` description table provides
human-readable labels for many entries.

Observed categories include:

- Actions: URI, Launch, GoToE, GoToR, SubmitForm, ImportData, JavaScript,
  named actions, OpenAction, additional actions (`/AA`), thread actions.
- JavaScript: document/page/annotation placement, `app.openDoc`,
  `this.submitForm`, `this.getURL`, `app.launchURL`, media/SOAP APIs,
  content extraction and viewer-specific browser APIs.
- Forms and XFA: XFA packets, XDP submission, FormCalc `Post()`, external XSLT,
  field/widget structures, AcroForm fields.
- Annotations and widgets: link, screen, text, button and hidden widget
  triggers; appearance and action dictionaries.
- External references and SSRF: remote file specifications, external
  XObjects, remote launch/import targets, UNC paths and URL parsing variants.
- XML: XXE fixtures through `XMLData.parse`, XFA XML, metadata-like packets.
- Embedded content: EICAR fixture, file specifications and embedded objects.
- Malformed structures: intentionally broken parens, dictionaries, xrefs and
  stream layouts.
- Browser/PDF.js-specific structures: font matrix injection, viewer APIs and
  XSS-oriented samples.
- Obfuscation levels 0-4: name/string encoding, JavaScript bracket notation and
  URI variation, Flate compression, and staged/base64 JavaScript wrappers.

Weaknesses:

- No stable module IDs such as `PDF-ACTION-001`.
- No schema for attack surface, target feature, required configuration,
  expected behaviour, safety classification, transformation compatibility or
  validation rules.
- No per-module generation function signature or test contract.
- No registry, filtering, inspection or composition API.
- No manifest describing which feature a given artifact exercises.
- No evidence separation between "generated", "accepted by a parser" and
  "observed callback".

## 6. Obfuscation and transformation

The reference implements a post-generation byte rewriter with levels 0-4:

- Level 1: PDF name hex encoding and string octal/hex encoding.
- Level 2: JavaScript bracket notation plus `javascript:` URI case/whitespace
  variation.
- Level 3: level 2 plus Flate stream compression.
- Level 4: level 3 plus JavaScript staging through decoder wrappers.

Useful concepts to reuse:

- Rewriting serialized PDF bytes can produce representation variants without
  changing the intended feature.
- Level-based composition is easy to explain.
- Flate compression and mixed escaping are valuable parser-differential cases.

DocHazard should improve this with:

- Declared input requirements, output guarantees, semantic-equivalence claims
  and reversibility.
- Deterministic randomization driven by a seed.
- Validation after transformation.
- Clear separation between safe representation changes and malformed output.
- No stealth or security-product bypass framing.

## 7. Callback integration

The reference embeds the supplied callback URL into documents. It does not:

- Run a local receiver.
- Generate unique per-test correlation identifiers.
- Store or export events.
- Correlate an observed request with a generated artifact.
- Distinguish expected from observed behaviour.
- Log minimal metadata in a structured format.
- Restrict callback destinations to authorized endpoints.

DocHazard's callback subsystem adds those controls and is implemented in the
local receiver, client, event store and correlation identifiers.

## 8. Validation

No structural validator is included. The reference relies on the target reader
or converter to accept or reject a sample. There is no built-in check that a
generated file has consistent xref offsets, resolvable references or correct
stream lengths.

This is the most important foundation gap. DocHazard implements a
dependency-free structural validator and records validation status separately
from generation.

## 9. Safety and reliability

Positive aspects:

- The tool is local and generation-only.
- It does not open generated documents itself.
- It uses argument parsing rather than a shell command string.
- It writes into a user-selected output directory.
- The README states authorized-use intent.

Gaps:

- No path traversal or output-size policy beyond `mkdir`.
- No structured error isolation; one failing template can abort the run.
- No resource limits or timeouts for external processing.
- No manifest or hash for artifacts.
- No tests that prove generation does not initiate network requests.
- Some payload categories go beyond DocHazard's stated non-goals (credential
  theft, command execution). DocHazard intentionally excludes those.

## 10. Documentation and licensing

The README is practical and explains usage, obfuscation levels and the callback
workflow. It is not an architecture document, test guide, security model or
module-development guide.

The project is BSD 2-Clause licensed. DocHazard does not copy source or sample
collections from it. The audit reuses concepts only (test-category coverage,
level-based obfuscation, controlled callback testing) and records the
attribution in this document.

## 11. Conclusions for DocHazard

Reusable conceptually:

- Broad PDF attack-surface taxonomy.
- Callback-driven external-interaction tests.
- Level-based representation variation.
- A single command that produces a corpus for a campaign.

Required improvements:

- Explicit object model and serializer.
- Deterministic construction and stable artifact identity.
- Structural validation and manifest generation.
- Module registry with IDs, metadata, safety classes and tests.
- Separate generation, transformation, execution and observation stages.
- Local callback receiver, correlation IDs and minimal event logging.
- Campaigns, processor adapters, timeouts and failure isolation.
- Structured JSON/Markdown evidence reports.
- A test suite covering serialization, references, streams, xrefs, safety and
  reproducibility.

Intentionally excluded:

- Credential harvesting and replay.
- Arbitrary command execution or persistence.
- Stealth and security-product evasion as a design goal.
- Uncontrolled network scanning or cloud-metadata access.
- Automatic opening or execution of generated documents.
