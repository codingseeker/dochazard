from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

__all__ = ["CampaignResult", "CampaignTestResult"]


@dataclass(frozen=True, slots=True)
class CampaignTestResult:
    module_id: str
    artifact_sha256: str
    transformed_sha256: str = ""
    artifact_path: str = ""
    validation_status: str = ""
    callback_observations: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    processor_results: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    error: str | None = None
    kind: str = "pdf-module"
    format_id: str = "pdf"
    generator: str = ""
    transform: dict[str, Any] = field(default_factory=dict)
    input_sha256: str = ""
    expected_valid: bool | None = None
    observed_valid: bool | None = None
    processor_versions: dict[str, Any] = field(default_factory=dict)
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "module_id": self.module_id,
            "artifact_sha256": self.artifact_sha256,
            "transformed_sha256": self.transformed_sha256,
            "artifact_path": self.artifact_path,
            "validation_status": self.validation_status,
            "callback_observations": list(self.callback_observations),
            "processor_results": list(self.processor_results),
            "error": self.error,
            "kind": self.kind,
            "format_id": self.format_id,
            "generator": self.generator,
            "transform": dict(self.transform),
            "input_sha256": self.input_sha256,
            "expected_valid": self.expected_valid,
            "observed_valid": self.observed_valid,
            "processor_versions": dict(self.processor_versions),
            "metadata": dict(self.metadata),
        }


@dataclass(frozen=True, slots=True)
class CampaignResult:
    campaign_id: str
    status: str
    tests: tuple[CampaignTestResult, ...] = field(default_factory=tuple)
    errors: tuple[str, ...] = field(default_factory=tuple)
    generated_count: int = 0
    completed: bool = True
    format_summaries: tuple[dict[str, Any], ...] = field(default_factory=tuple)
    metrics: dict[str, Any] = field(default_factory=dict)
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "campaign_id": self.campaign_id,
            "status": self.status,
            "tests": [test.to_dict() for test in self.tests],
            "errors": list(self.errors),
            "generated_count": self.generated_count,
            "completed": self.completed,
            "format_summaries": [dict(item) for item in self.format_summaries],
            "metrics": dict(self.metrics),
            "provenance": dict(self.provenance),
        }
