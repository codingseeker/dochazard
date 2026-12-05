from __future__ import annotations

import csv
import html
import io
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dochazard.campaign import CampaignConfig, CampaignResult

__all__ = [
    "Report",
    "build_csv_report",
    "build_html_report",
    "build_json_report",
    "build_markdown_report",
    "build_provenance_manifest",
    "build_sarif_report",
    "write_report_bundle",
]


@dataclass(frozen=True, slots=True)
class Report:
    project_version: str
    campaign_id: str
    campaign: CampaignConfig
    generated_at: str
    result: CampaignResult
    evidence_references: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        tests: list[dict[str, Any]] = []
        for test in self.result.tests:
            tests.append(
                {
                    "test_id": test.module_id,
                    "module_id": test.module_id,
                    "format_id": test.format_id,
                    "kind": test.kind,
                    "generator": test.generator,
                    "artifact_path": test.artifact_path,
                    "artifact_sha256": test.artifact_sha256,
                    "input_sha256": test.input_sha256,
                    "transformed_sha256": test.transformed_sha256,
                    "validation_status": test.validation_status,
                    "expected_valid": test.expected_valid,
                    "observed_valid": test.observed_valid,
                    "transform_level": self.campaign.transforms_level,
                    "transform": dict(test.transform),
                    "processor_results": [dict(item) for item in test.processor_results],
                    "processor_versions": dict(test.processor_versions),
                    "callback_observations": [dict(item) for item in test.callback_observations],
                    "metadata": dict(test.metadata),
                    "error": test.error,
                }
            )
        return {
            "project_version": self.project_version,
            "campaign_id": self.campaign_id,
            "campaign": self.campaign.to_dict(),
            "generated_at": self.generated_at,
            "status": self.result.status,
            "tests": tests,
            "errors": list(self.result.errors),
            "format_summaries": [dict(item) for item in self.result.format_summaries],
            "metrics": dict(self.result.metrics),
            "processor_compatibility": _processor_compatibility(self.result),
            "provenance": dict(self.result.provenance),
            "evidence_references": list(self.evidence_references),
            "limitations": list(self.limitations),
        }


def _processor_compatibility(result: CampaignResult) -> dict[str, Any]:
    matrix: dict[str, dict[str, Any]] = {}
    for test in result.tests:
        for item in test.processor_results:
            name = str(item.get("processor"))
            entry = matrix.setdefault(
                name,
                {
                    "processor": name,
                    "version": item.get("version"),
                    "formats": set(),
                    "operations": set(),
                    "available": 0,
                    "unavailable": 0,
                    "runs": 0,
                    "returncodes": set(),
                },
            )
            if entry.get("version") is None and item.get("version") is not None:
                entry["version"] = item.get("version")
            entry["formats"].add(str(item.get("format_id") or test.format_id))
            entry["operations"].add(str(item.get("operation")))
            entry["runs"] += 1
            if item.get("available"):
                entry["available"] += 1
            else:
                entry["unavailable"] += 1
            entry["returncodes"].add(int(item.get("returncode", 0)))
    rows: list[dict[str, Any]] = []
    for name in sorted(matrix):
        entry = matrix[name]
        rows.append(
            {
                "processor": name,
                "version": entry["version"],
                "formats": sorted(entry["formats"]),
                "operations": sorted(entry["operations"]),
                "available": entry["available"],
                "unavailable": entry["unavailable"],
                "runs": entry["runs"],
                "returncodes": sorted(entry["returncodes"]),
            }
        )
    return {"processors": rows}


def build_json_report(
    *,
    campaign_result: CampaignResult,
    campaign: CampaignConfig,
    project_version: str,
) -> dict[str, Any]:
    report = Report(
        project_version=project_version,
        campaign_id=campaign_result.campaign_id,
        campaign=campaign,
        generated_at=datetime.now(UTC).isoformat(),
        result=campaign_result,
        evidence_references=tuple(
            sorted(
                {str(test.artifact_path) for test in campaign_result.tests if test.artifact_path}
            )
        ),
        limitations=(
            "Structural validation is not a safety or exploitability verdict.",
            "Processor availability depends on the local environment.",
        ),
    )
    return report.to_dict()


def build_markdown_report(report: dict[str, Any]) -> str:
    metrics = report.get("metrics", {})
    lines = [
        "# DocHazard Campaign Report",
        "",
        "## Executive summary",
        "",
        f"- Campaign: {report.get('campaign_id', '<unknown>')}",
        f"- Status: {report.get('status', '<unknown>')}",
        f"- Generated: {report.get('generated_at', '<unknown>')}",
        f"- Tests: {len(report.get('tests', []))}",
        f"- Validity match rate: {metrics.get('validity_match_rate', 0.0):.2%}",
        "",
        "## Scope and configuration",
        "",
        f"- Campaign ID: {report.get('campaign_id', '<unknown>')}",
        f"- Formats: {', '.join(report.get('campaign', {}).get('formats', [])) or 'none'}",
        f"- Modules: {', '.join(report.get('campaign', {}).get('modules', [])) or 'none'}",
        f"- Transforms level: {report.get('campaign', {}).get('transforms_level', 0)}",
        f"- Seed: {report.get('campaign', {}).get('seed', 0)}",
        f"- Max documents: {report.get('campaign', {}).get('max_documents', 0)}",
        "",
        "## Per-format statistics",
        "",
    ]
    for item in report.get("format_summaries", []):
        lines.append(
            f"- {item.get('format_id')}: count={item.get('count')} valid={item.get('valid')} invalid={item.get('invalid')} mismatches={item.get('mismatches')}"
        )
    if not report.get("format_summaries"):
        lines.append("- No format summaries recorded.")
    lines.extend(["", "## Test coverage", ""])
    for test in report.get("tests", []):
        lines.append(
            f"- {test.get('test_id')} ({test.get('format_id')}): {test.get('validation_status')}"
        )
    lines.extend(["", "## Generated artifacts", ""])
    for test in report.get("tests", []):
        lines.append(
            f"- `{test.get('test_id')}`: `{test.get('artifact_sha256')}` input=`{test.get('input_sha256')}`"
        )
    lines.extend(["", "## Processor compatibility", ""])
    for item in report.get("processor_compatibility", {}).get("processors", []):
        lines.append(
            f"- {item.get('processor')} {item.get('version') or 'unknown'}: formats={','.join(item.get('formats', []))} available={item.get('available')}/{item.get('runs')}"
        )
    if not report.get("processor_compatibility", {}).get("processors"):
        lines.append("- No processor results recorded.")
    lines.extend(["", "## Observed behavior", ""])
    for test in report.get("tests", []):
        for observation in test.get("callback_observations", []):
            lines.append(f"- {test.get('test_id')}: {observation.get('status')}")
    if not any(test.get("callback_observations") for test in report.get("tests", [])):
        lines.append("- No callback observations recorded.")
    lines.extend(["", "## Confirmed external interactions", ""])
    lines.append("No external interaction is confirmed without an explicit target and observation.")
    lines.extend(["", "## Errors and failures", ""])
    for error in report.get("errors", []):
        lines.append(f"- {error}")
    if not report.get("errors"):
        lines.append("- No errors recorded.")
    lines.extend(["", "## Evidence", ""])
    for reference in report.get("evidence_references", []):
        lines.append(f"- {reference}")
    if not report.get("evidence_references"):
        lines.append("- No artifact paths recorded.")
    lines.extend(["", "## Limitations", ""])
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    lines.extend(
        [
            "",
            "## Reproduction instructions",
            "",
            "Run the same campaign with the same seed, selected formats/modules, and processor set.",
            "",
        ]
    )
    return "\n".join(lines)


def build_html_report(report: dict[str, Any]) -> str:
    def esc(value: object) -> str:
        return html.escape(str(value))

    rows = []
    for test in report.get("tests", []):
        rows.append(
            "<tr>"
            f"<td>{esc(test.get('test_id'))}</td>"
            f"<td>{esc(test.get('format_id'))}</td>"
            f"<td>{esc(test.get('validation_status'))}</td>"
            f"<td>{esc(test.get('expected_valid'))}</td>"
            f"<td>{esc(test.get('observed_valid'))}</td>"
            f"<td><code>{esc(test.get('artifact_sha256'))}</code></td>"
            "</tr>"
        )
    summary_rows = []
    for item in report.get("format_summaries", []):
        summary_rows.append(
            "<tr>"
            f"<td>{esc(item.get('format_id'))}</td>"
            f"<td>{esc(item.get('count'))}</td>"
            f"<td>{esc(item.get('valid'))}</td>"
            f"<td>{esc(item.get('invalid'))}</td>"
            f"<td>{esc(item.get('mismatches'))}</td>"
            "</tr>"
        )
    compat_rows = []
    for item in report.get("processor_compatibility", {}).get("processors", []):
        compat_rows.append(
            "<tr>"
            f"<td>{esc(item.get('processor'))}</td>"
            f"<td>{esc(item.get('version') or '')}</td>"
            f"<td>{esc(','.join(item.get('formats', [])))}</td>"
            f"<td>{esc(item.get('available'))}/{esc(item.get('runs'))}</td>"
            "</tr>"
        )
    metrics = report.get("metrics", {})
    return "\n".join(
        [
            "<!doctype html>",
            "<html lang='en'><head><meta charset='utf-8'>",
            f"<title>DocHazard Campaign {esc(report.get('campaign_id', ''))}</title>",
            "<style>body{font-family:system-ui,sans-serif;margin:2rem;line-height:1.4}table{border-collapse:collapse;width:100%;margin:1rem 0}th,td{border:1px solid #ccc;padding:.4rem;text-align:left;vertical-align:top}code{font-size:.9em}</style>",
            "</head><body>",
            "<h1>DocHazard Campaign Report</h1>",
            f"<p><strong>Campaign:</strong> {esc(report.get('campaign_id'))}<br>",
            f"<strong>Status:</strong> {esc(report.get('status'))}<br>",
            f"<strong>Generated:</strong> {esc(report.get('generated_at'))}<br>",
            f"<strong>Validity match rate:</strong> {esc(format(metrics.get('validity_match_rate', 0.0), '.2%'))}</p>",
            "<h2>Per-format statistics</h2>",
            "<table><thead><tr><th>Format</th><th>Count</th><th>Valid</th><th>Invalid</th><th>Mismatches</th></tr></thead>",
            f"<tbody>{''.join(summary_rows) or '<tr><td colspan=5>None</td></tr>'}</tbody></table>",
            "<h2>Processor compatibility</h2>",
            "<table><thead><tr><th>Processor</th><th>Version</th><th>Formats</th><th>Available/Runs</th></tr></thead>",
            f"<tbody>{''.join(compat_rows) or '<tr><td colspan=4>None</td></tr>'}</tbody></table>",
            "<h2>Tests</h2>",
            "<table><thead><tr><th>Test</th><th>Format</th><th>Status</th><th>Expected valid</th><th>Observed valid</th><th>Artifact SHA-256</th></tr></thead>",
            f"<tbody>{''.join(rows) or '<tr><td colspan=6>None</td></tr>'}</tbody></table>",
            "<h2>Errors</h2>",
            "<ul>",
            "".join(f"<li>{esc(error)}</li>" for error in report.get("errors", []))
            or "<li>None</li>",
            "</ul>",
            "</body></html>",
        ]
    )


def build_csv_report(report: dict[str, Any]) -> str:
    output = io.StringIO()
    fieldnames = [
        "test_id",
        "format_id",
        "kind",
        "generator",
        "artifact_sha256",
        "input_sha256",
        "validation_status",
        "expected_valid",
        "observed_valid",
        "error",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames, lineterminator="\n")
    writer.writeheader()
    for test in report.get("tests", []):
        writer.writerow({name: test.get(name, "") for name in fieldnames})
    return output.getvalue()


def build_sarif_report(report: dict[str, Any]) -> dict[str, Any]:
    results = []
    rules: dict[str, dict[str, Any]] = {}
    for test in report.get("tests", []):
        if test.get("error"):
            rule_id = "dochazard/campaign/error"
            rules.setdefault(
                rule_id,
                {
                    "id": rule_id,
                    "name": "campaignError",
                    "shortDescription": {"text": "Campaign test execution error"},
                },
            )
            results.append(
                {
                    "ruleId": rule_id,
                    "level": "error",
                    "message": {"text": str(test.get("error"))},
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": str(test.get("artifact_path"))}
                            }
                        }
                    ],
                    "properties": {
                        "testId": test.get("test_id"),
                        "formatId": test.get("format_id"),
                        "artifactSha256": test.get("artifact_sha256"),
                    },
                }
            )
        if test.get("expected_valid") is not None and test.get("expected_valid") != test.get(
            "observed_valid"
        ):
            rule_id = "dochazard/validation/mismatch"
            rules.setdefault(
                rule_id,
                {
                    "id": rule_id,
                    "name": "validityMismatch",
                    "shortDescription": {
                        "text": "Observed validity differed from expected validity"
                    },
                },
            )
            results.append(
                {
                    "ruleId": rule_id,
                    "level": "warning",
                    "message": {
                        "text": (
                            f"expected valid={test.get('expected_valid')} "
                            f"observed valid={test.get('observed_valid')}"
                        )
                    },
                    "locations": [
                        {
                            "physicalLocation": {
                                "artifactLocation": {"uri": str(test.get("artifact_path"))}
                            }
                        }
                    ],
                    "properties": {
                        "testId": test.get("test_id"),
                        "formatId": test.get("format_id"),
                        "artifactSha256": test.get("artifact_sha256"),
                    },
                }
            )
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "DocHazard",
                        "version": str(report.get("project_version", "")),
                        "rules": list(rules.values()),
                    }
                },
                "invocations": [
                    {
                        "executionSuccessful": report.get("status") == "completed",
                        "properties": {
                            "campaignId": report.get("campaign_id"),
                            "generatedAt": report.get("generated_at"),
                        },
                    }
                ],
                "results": results,
            }
        ],
    }


def build_provenance_manifest(report: dict[str, Any]) -> dict[str, Any]:
    provenance = dict(report.get("provenance", {}))
    provenance.setdefault("campaign_id", report.get("campaign_id"))
    provenance.setdefault("generated_at", report.get("generated_at"))
    provenance.setdefault("project_version", report.get("project_version"))
    if "artifacts" not in provenance:
        provenance["artifacts"] = [
            {
                "test_id": test.get("test_id"),
                "format_id": test.get("format_id"),
                "artifact_sha256": test.get("artifact_sha256"),
                "input_sha256": test.get("input_sha256"),
                "artifact_path": test.get("artifact_path"),
            }
            for test in report.get("tests", [])
        ]
    return provenance


def write_report_bundle(
    report: dict[str, Any],
    *,
    output_dir: str | Path,
    basename: str = "report",
) -> dict[str, str]:
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    files = {
        "json": root / f"{basename}.json",
        "markdown": root / f"{basename}.md",
        "html": root / f"{basename}.html",
        "csv": root / f"{basename}.csv",
        "sarif": root / f"{basename}.sarif",
        "provenance": root / f"{basename}.provenance.json",
    }
    files["json"].write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    files["markdown"].write_text(build_markdown_report(report), encoding="utf-8")
    files["html"].write_text(build_html_report(report), encoding="utf-8")
    files["csv"].write_text(build_csv_report(report), encoding="utf-8")
    files["sarif"].write_text(
        json.dumps(build_sarif_report(report), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    files["provenance"].write_text(
        json.dumps(build_provenance_manifest(report), indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    return {key: str(path) for key, path in files.items()}
