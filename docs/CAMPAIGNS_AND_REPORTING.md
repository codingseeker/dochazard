# Campaigns and Reporting

## Campaign configuration

Campaign configuration supports PDF module selection and format-test selection.

Relevant fields:

- `modules`: PDF module IDs.
- `formats`: format IDs for per-format campaign execution.
- `format_tests`: explicit format test IDs.
- `processors`: processor names to run for each artifact.
- `transforms_level`: PDF transform level applied to module artifacts.
- `seed`: deterministic seed used by generators and transforms.
- `max_documents`: maximum number of generated artifacts.
- `report_format`: `json`, `markdown`, `html`, `csv`, or `sarif`.

Example:

```json
{
  "name": "mixed-campaign",
  "campaign_id": "camp-mixed-001",
  "modules": ["PDF-ACTION-001"],
  "formats": ["png", "docx", "xml"],
  "processors": ["file", "exiftool", "unzip"],
  "seed": 7,
  "transforms_level": 1,
  "max_documents": 20,
  "report_format": "json"
}
```

## Execution

`run_campaign` executes selected PDF modules and selected format tests.

For each artifact it records:

- Artifact path and SHA-256.
- Input SHA-256.
- Transformed SHA-256 when a PDF transform is applied.
- Generator and transform/mutation metadata.
- Expected and observed structural validity.
- Processor results and processor versions.
- Callback observations for external-interaction PDF modules.

Format tests are selected from `dochazard.testing.get_format_test_registry()`.

## Reproducibility

Given the same config, seed, selected modules/formats/tests, and processor set,
DocHazard generates deterministic artifacts and records the same provenance
fields. Processor availability and versions are environment-dependent and are
recorded in results.

## Summaries and metrics

Campaign results include:

- `format_summaries`: per-format counts, valid/invalid counts, expected/observed
  validity counts, mismatches, and errors.
- `metrics`: total tests, success/failure counts, validity match rate, callback
  observation count, processor result counts, and format count.
- `provenance`: campaign inputs, processor versions, and per-artifact hashes.

## Reports

Report builders produce:

- JSON: full machine-readable report.
- Markdown: human-readable summary.
- HTML: browser-readable summary.
- CSV: test-level summary rows.
- SARIF: validity mismatches and campaign execution errors mapped to SARIF
  results.
- Provenance manifest: artifact hashes and generation metadata.

CLI examples:

```bash
dochazard campaign create --name mixed --campaign-id camp-001 --formats png,xml --output campaign.json
dochazard campaign run --config campaign.json
dochazard campaign report --config campaign.json --format html --output ./out
dochazard report --config campaign.json --format sarif --output ./out/report.sarif
```

## Inspection commands

```bash
dochazard formats list
dochazard detect sample.png
dochazard inspect sample.png --json
dochazard processors list --format png
```

`detect` and `inspect` use content signatures. Unknown formats and inspection
errors return non-zero exit codes.
