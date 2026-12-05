# Examples

All commands in sections 1-8 work in DocHazard 1.0. This guide shows the
implemented CLI surface for environment checks, generation, module inspection,
transformation, validation, configuration, callbacks, campaigns, reports and
differential comparison.

## 1. Environment check

```bash
$ dochazard doctor
DocHazard environment check
[OK] python (required): 3.14.8
[OK] package (required): dochazard 1.0.0
[OK] output_directory (required): artifacts can be created under .
[OK] configuration (required): no configuration file found
[OK] modules (required): 40 registered test modules
[OK] transformations (required): 19 registered transformations
[WARN] tool:qpdf (optional): not installed
[OK] tool:pdfinfo (optional): /usr/bin/pdfinfo
[OK] tool:pdftotext (optional): /usr/bin/pdftotext
[WARN] tool:mutool (optional): not installed
[OK] network (optional): disabled
```

JSON form:

```bash
dochazard doctor --json
```

```json
{
  "ok": true,
  "checks": [
    {
      "name": "python",
      "required": true,
      "ok": true,
      "detail": "3.14.8"
    }
  ]
}
```

The JSON object is abbreviated here; the actual output includes every check
shown in the text form above.

## 2. Generate a minimal PDF

```bash
dochazard generate --output ./artifacts --seed 42
```

```text
generated: artifacts/minimal.pdf
sha256:    <64 hex characters>
size:      <byte count> bytes
validation: valid
```

Generate a named file with custom content:

```bash
dochazard generate \
  --output ./artifacts/demo.pdf \
  --title "Parser Test" \
  --text "This is a foundation document." \
  --seed 7
```

Machine-readable result:

```bash
dochazard generate --output ./artifacts --json
```

```json
{
  "status": "generated",
  "path": "artifacts/minimal.pdf",
  "sha256": "<hash>",
  "size": 1004,
  "seed": 0,
  "validation": {
    "valid": true,
    "path": null,
    "sha256": "<hash>",
    "version": "1.7",
    "object_count": 6,
    "error_count": 0,
    "warning_count": 0,
    "issues": []
  }
}
```

The exact size and hash depend on the title, text and seed.

## 3. Inspect the module library

```bash
dochazard modules list
dochazard modules list --category actions
dochazard modules categories
```

Inspect one module in text or JSON form:

```bash
dochazard modules info PDF-ACTION-001
dochazard modules info PDF-JS-001 --json
```

```json
{
  "id": "PDF-ACTION-001",
  "name": "URI action",
  "description": "A link annotation carries a URI action.",
  "category": "actions",
  "target_feature": "annotation /A /S /URI",
  "expected_document_behavior": "The PDF contains a link annotation with a URI action.",
  "expected_security_behavior": "A reader may offer to open the configured URI.",
  "safety_classification": "controlled",
  "external_interaction": "optional",
  "required_configuration": [],
  "references": ["ISO 32000-2:2020 12.6.4.7"],
  "tags": ["action", "uri"],
  "version": "1.0.0",
  "expected_structurally_valid": true,
  "notes": []
}
```

## 4. Generate module artifacts

Generate one module:

```bash
dochazard generate --module PDF-ACTION-001 --output ./artifacts
```

Generate several modules into a directory:

```bash
dochazard generate \
  --module PDF-ACTION-001,PDF-ACTION-002 \
  --output ./artifacts/modules
```

Generate a category, excluding one module:

```bash
dochazard generate \
  --category javascript \
  --exclude PDF-JS-008 \
  --output ./artifacts/javascript
```

Generate every module and list the selection without writing files:

```bash
dochazard generate --all --output ./artifacts/all
dochazard generate --list
```

Machine-readable result for one module:

```json
{
  "status": "generated",
  "module": "PDF-ACTION-001",
  "module_name": "URI action",
  "category": "actions",
  "path": "artifacts/pdf-action-001.pdf",
  "sha256": "<hash>",
  "size": 1378,
  "seed": 0,
  "expected_structurally_valid": true,
  "validation": {
    "module": "PDF-ACTION-001",
    "valid": true,
    "structural": {},
    "checks": [],
    "errors": []
  }
}
```

Multiple modules produce a summary object with an `artifacts` list. Module
artifacts are named from their IDs, for example `pdf-action-001.pdf`.

External targets default to the reserved `.invalid` domain. Supply an explicit
target only for an authorized environment:

```bash
dochazard generate \
  --module PDF-ACTION-001 \
  --external-target https://callback.example.test/action-1 \
  --output ./artifacts
```

No request is made during generation.

## 5. Transform a PDF

List transformations:

```bash
dochazard transform --list
```

```text
0  identity                      Identity / reserialization [input-dependent]
1  name-encoding-hex             Hexadecimal name encoding [valid]
1  string-encoding-hex           Hexadecimal string encoding [valid]
1  string-encoding-literal       Literal string encoding [valid]
1  whitespace-pretty             Pretty whitespace [valid]
...
4  malformed-stream-length      Malformed stream length [invalid]
```

Apply a level pipeline:

```bash
dochazard transform ./artifacts/minimal.pdf --level 2 --output ./artifacts/level2.pdf
```

Apply specific transformations:

```bash
dochazard transform ./artifacts/minimal.pdf \
  --transform name-encoding-hex \
  --transform whitespace-pretty \
  --output ./artifacts/encoded.pdf
```

Inspect the result:

```text
transformed: artifacts/level2.pdf
sha256:      <hash>
size:        <byte count> bytes
transforms:  renumber-objects, dictionary-order, name-encoding-hex, string-encoding-hex, whitespace-pretty, object-order
validity:    verified-valid (expected valid)
validation:  valid
```

JSON output:

```json
{
  "status": "ok",
  "input": "artifacts/minimal.pdf",
  "path": "artifacts/level2.pdf",
  "sha256": "<hash>",
  "input_sha256": "<hash>",
  "size": 2371,
  "seed": 0,
  "level": 2,
  "transformations": [
    "renumber-objects",
    "dictionary-order",
    "name-encoding-hex",
    "string-encoding-hex",
    "whitespace-pretty",
    "object-order"
  ],
  "expected_validity": "valid",
  "validity_status": "verified-valid",
  "semantic_equivalence_expected": true,
  "validation": {
    "valid": true,
    "error_count": 0,
    "warning_count": 0
  },
  "notes": []
}
```

Level 4 deliberately produces a malformed document:

```bash
dochazard transform ./artifacts/minimal.pdf --level 4 --output ./artifacts/broken.pdf
```

```text
validity:    verified-invalid (expected invalid)
validation:  invalid
```

The command exits 0 because the invalid result is the declared outcome. Use
`--no-validate` only when validation is deliberately deferred; the result is
classified as `validation-skipped`.

## 6. Validate

```bash
dochazard validate ./artifacts/minimal.pdf
```

```text
[PASS] artifacts/minimal.pdf (version 1.7, 6 objects)
summary: 1 checked, 1 valid, 0 invalid
```

Invalid file:

```bash
printf 'not a pdf' > invalid.pdf
dochazard validate invalid.pdf
```

```text
[FAIL] invalid.pdf
  error: invalid-header: file does not start with %PDF-x.y
  error: missing-eof: %%EOF marker not found
  error: xref-parse-error: startxref not found
summary: 1 checked, 0 valid, 1 invalid
```

Directory validation:

```bash
dochazard validate ./artifacts --json
```

## 7. Configuration and logging

`dochazard.toml`:

```toml
[dochazard]
output_dir = "results"
seed = 4812
log_level = "info"
log_format = "json"
max_artifact_bytes = 10485760
network_enabled = false
validate_after_generate = true
```

Show resolved values:

```bash
dochazard config show
```

```text
output_dir = results
seed = 4812
log_level = info
log_format = json
max_artifact_bytes = 10485760
network_enabled = False
validate_after_generate = True
config_path = /path/to/dochazard.toml
```

Environment override:

```bash
DOCHAZARD_SEED=99 dochazard generate --json
```

JSON logs remain on stderr:

```bash
dochazard --verbose --log-format json doctor
```

## 8. Callbacks, campaigns, reports and differential comparison

### 8.1 Local callback receiver

```bash
dochazard callback start --host 127.0.0.1 --port 8080
dochazard callback send \
  --campaign-id camp-1 \
  --module-id PDF-ACTION-001 \
  --artifact-sha256 <artifact-sha256> \
  --url http://127.0.0.1:8080/callback
dochazard callback events
dochazard callback stop
```

The receiver binds to loopback by default. The client sends events only when
network access is enabled.

### 8.2 Campaigns

Create a campaign configuration:

```bash
dochazard campaign create \
  --name local-parser-assessment \
  --campaign-id camp-2026-12-05 \
  --modules PDF-ACTION-001,PDF-JS-001 \
  --output ./campaigns/local.json
```

Run it:

```bash
dochazard campaign run --config ./campaigns/local.json --json
dochazard campaign status
dochazard campaign report --config ./campaigns/local.json --format markdown
```

Example campaign configuration:

```json
{
  "name": "local-parser-assessment",
  "campaign_id": "camp-2026-12-05",
  "modules": ["PDF-ACTION-001", "PDF-JS-001"],
  "transforms_level": 2,
  "seed": 4812,
  "output_dir": "./results",
  "processors": [],
  "network_enabled": false,
  "callback": {
    "base_url": "http://127.0.0.1:8080/callback"
  },
  "report_format": "json"
}
```

### 8.3 Reports

Build a report directly from a campaign result:

```bash
dochazard report --config ./campaigns/local.json --format json
dochazard report --config ./campaigns/local.json --format markdown
```

### 8.4 Processor targets and differential comparison

List and check processor adapters:

```bash
dochazard targets list
dochazard targets check
```

Compare processor results for an artifact:

```bash
dochazard differential --artifact ./artifacts/pdf-action-001.pdf --processors pdfinfo --json
```

Compare two documents through the loader:

```bash
dochazard differential --artifact ./artifacts/pdf-action-001.pdf --processors qpdf,pdftotext --operation check --json
```

### 8.5 Full workflow

```bash
dochazard doctor
dochazard generate --module PDF-ACTION-001 --output ./artifacts
dochazard transform ./artifacts/pdf-action-001.pdf --level 2 --output ./artifacts/transformed.pdf
dochazard validate ./artifacts/transformed.pdf
dochazard campaign create --name local --campaign-id camp-1 --modules PDF-ACTION-001 --output ./campaigns/local.json
dochazard campaign run --config ./campaigns/local.json --json
```

Do not rely on unlisted commands in automated workflows. Every command above is
implemented and covered by the automated test suite.
