from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dochazard.callback import CallbackConfig

__all__ = ["CampaignConfig", "CampaignError"]


class CampaignError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class CampaignConfig:
    name: str
    campaign_id: str
    description: str = ""
    modules: tuple[str, ...] = ()
    formats: tuple[str, ...] = ()
    format_tests: tuple[str, ...] = ()
    transforms_level: int = 0
    seed: int = 0
    output_dir: str = "results"
    processors: tuple[str, ...] = ()
    execution_timeout_seconds: float = 30.0
    max_documents: int = 50
    network_enabled: bool = True
    callback: CallbackConfig = field(
        default_factory=lambda: CallbackConfig(base_url="http://127.0.0.1:8080/callback")
    )
    report_format: str = "json"

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name.strip():
            raise CampaignError("campaign name must be a non-empty string")
        if not isinstance(self.campaign_id, str) or not self.campaign_id.strip():
            raise CampaignError("campaign id must be a non-empty string")
        if not isinstance(self.modules, tuple):
            raise CampaignError("campaign modules must be a tuple")
        if not isinstance(self.formats, tuple):
            raise CampaignError("campaign formats must be a tuple")
        if not isinstance(self.format_tests, tuple):
            raise CampaignError("campaign format_tests must be a tuple")
        if not 0 <= self.transforms_level <= 4:
            raise CampaignError("campaign transforms_level must be between 0 and 4")
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise CampaignError("campaign seed must be a non-negative integer")
        if not isinstance(self.output_dir, str) or not self.output_dir.strip():
            raise CampaignError("campaign output_dir must be a non-empty string")
        if not isinstance(self.processors, tuple):
            raise CampaignError("campaign processors must be a tuple")
        if (
            isinstance(self.execution_timeout_seconds, bool)
            or not isinstance(self.execution_timeout_seconds, (int, float))
            or self.execution_timeout_seconds <= 0
        ):
            raise CampaignError("campaign execution_timeout_seconds must be positive")
        if (
            isinstance(self.max_documents, bool)
            or not isinstance(self.max_documents, int)
            or self.max_documents < 1
        ):
            raise CampaignError("campaign max_documents must be a positive integer")
        if not isinstance(self.network_enabled, bool):
            raise CampaignError("campaign network_enabled must be a boolean")
        if self.report_format not in {"json", "markdown", "html", "csv", "sarif"}:
            raise CampaignError("campaign report_format must be json, markdown, html, csv or sarif")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "campaign_id": self.campaign_id,
            "description": self.description,
            "modules": list(self.modules),
            "formats": list(self.formats),
            "format_tests": list(self.format_tests),
            "transforms_level": self.transforms_level,
            "seed": self.seed,
            "output_dir": self.output_dir,
            "processors": list(self.processors),
            "execution_timeout_seconds": self.execution_timeout_seconds,
            "max_documents": self.max_documents,
            "network_enabled": self.network_enabled,
            "callback": self.callback.to_dict(),
            "report_format": self.report_format,
        }
