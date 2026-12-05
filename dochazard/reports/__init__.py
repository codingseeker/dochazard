from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from dochazard.campaign import CampaignConfig, CampaignResult

__all__ = ["Report", "build_json_report", "build_markdown_report"]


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
                    "module_id": test.module_id,
                    "test_identifier": test.module_id,
                    "artifact_path": test.artifact_path,
                    "artifact_sha256": test.artifact_sha256,
                    "validation_status": test.validation_status,
                    "transform_level": self.campaign.transforms_level,
                    "processor_results": list(test.processor_results),
                    "callback_observations": list(test.callback_observations),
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
            "evidence_references": list(self.evidence_references),
            "limitations": list(self.limitations),
        }


def build_json_report(
    *,
    campaign_result: CampaignResult,
    campaign: CampaignConfig,
    project_version: str,
) -> dict[str, Any]:
    from datetime import UTC, datetime

    report = Report(
        project_version=project_version,
        campaign_id=campaign_result.campaign_id,
        campaign=campaign,
        generated_at=datetime.now(UTC).isoformat(),
        result=campaign_result,
    )
    payload = report.to_dict()
    payload["generated_at"] = datetime.now(UTC).isoformat()
    return payload


def build_markdown_report(report: dict[str, Any]) -> str:
    lines = [
        "# DocHazard Campaign Report",
        "",
        "## Executive summary",
        "",
        f"- Campaign: {report.get('campaign_id', '<unknown>')}",
        f"- Status: {report.get('status', '<unknown>')}",
        f"- Generated: {report.get('generated_at', '<unknown>')}",
        f"- Tests: {len(report.get('tests', []))}",
        "",
        "## Scope and configuration",
        "",
        f"- Campaign ID: {report.get('campaign_id', '<unknown>')}",
        f"- Transforms level: {report.get('campaign', {}).get('transforms_level', 0)}",
        f"- Seed: {report.get('campaign', {}).get('seed', 0)}",
        f"- Max documents: {report.get('campaign', {}).get('max_documents', 0)}",
        "",
        "## Test coverage",
        "",
    ]
    for test in report.get("tests", []):
        lines.append(f"- Module {test.get('module_id')}: {test.get('validation_status')}")
    lines.extend(
        [
            "",
            "## Generated artifacts",
            "",
        ]
    )
    for test in report.get("tests", []):
        lines.append(f"- `{test.get('module_id')}`: `{test.get('artifact_sha256')}`")
    lines.extend(["", "## Processor compatibility", ""])
    for test in report.get("tests", []):
        for result in test.get("processor_results", []):
            lines.append(
                f"- {result.get('processor')}: returncode {result.get('returncode')} available {result.get('available')}"
            )
    lines.extend(["", "## Observed behavior", ""])
    for test in report.get("tests", []):
        for observation in test.get("callback_observations", []):
            lines.append(f"- {test.get('module_id')}: {observation.get('status')}")
    lines.extend(["", "## Confirmed external interactions", ""])
    lines.append("No external interaction is confirmed without an explicit target and observation.")
    lines.extend(["", "## Errors and failures", ""])
    for error in report.get("errors", []):
        lines.append(f"- {error}")
    lines.extend(["", "## Evidence", ""])
    for reference in report.get("evidence_references", []):
        lines.append(f"- {reference}")
    lines.extend(["", "## Limitations", ""])
    for limitation in report.get("limitations", []):
        lines.append(f"- {limitation}")
    lines.extend(
        [
            "",
            "## Reproduction instructions",
            "",
            "Run the documented campaign command with a deterministic seed and repeat the campaign.",
            "",
        ]
    )
    return "\n".join(lines)
