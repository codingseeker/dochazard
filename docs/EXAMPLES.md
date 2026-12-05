# Examples

All examples in the first section work in DocHazard 0.1.0. The final section
shows planned interfaces and is explicitly not implemented yet.

## 1. Environment check

```bash
$ dochazard doctor
DocHazard environment check
[OK] python (required): 3.14.8
[OK] package (required): dochazard 0.1.0
[OK] output_directory (required): artifacts can be created under .
[OK] configuration (required): no configuration file found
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

## 3. Validate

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

## 4. Configuration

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

## 5. Logging

```bash
dochazard --verbose --log-format json doctor
```

Each log line is a JSON object on stderr. Command output remains on stdout.

## 6. Planned interfaces (not implemented in 0.1)

The following commands appear in the target specification but are **not
available** yet. They are shown to document the intended direction.

### Module library (0.2, planned)

```bash
dochazard modules list
dochazard modules list --category actions
dochazard modules info PDF-ACTION-001
dochazard generate --module PDF-ACTION-001
```

### Transformations (0.3, planned)

```bash
dochazard transform input.pdf --level 2 --output transformed.pdf
```

### Callback receiver (0.4, planned)

```bash
dochazard callback start --host 127.0.0.1 --port 8080
dochazard callback events
```

### Campaigns (0.5, planned)

```yaml
campaign:
  name: local-pdf-parser-assessment
  seed: 4812
  modules:
    - PDF-ACTION-001
    - PDF-SSRF-001
    - PDF-FORM-001
  transforms:
    level: 2
  execution:
    timeout: 10
    max_documents: 50
    network: false
  output:
    directory: ./results
```

```bash
dochazard campaign run campaign.yaml
dochazard campaign report
```

### Reports (0.6, planned)

```bash
dochazard report --format json
dochazard report --format markdown
```

Do not rely on planned commands in automated workflows until the corresponding
phase is complete and documented as available.
