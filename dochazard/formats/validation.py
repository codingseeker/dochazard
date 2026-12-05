from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dochazard.formats.inventory import EmbeddedInventory, build_inventory
from dochazard.formats.models import Finding, InspectionLimits, InspectionReport
from dochazard.formats.polyglot import PolyglotReport, scan_polyglots
from dochazard.formats.registry import inspect_bytes, inspect_file

__all__ = [
    "FormatValidationResult",
    "SecurityAssessment",
    "StructuralValidation",
    "validate_bytes",
    "validate_file",
]

_ACTIVE_MARKERS = (
    "active",
    "script",
    "javascript",
    "macro",
    "ole",
    "object",
    "event-handler",
    "iframe",
    "embed",
    "form",
    "entity",
    "field",
    "altchunk",
    "html-script",
    "svg-script",
    "markdown-script",
)
_EXTERNAL_MARKERS = (
    "external",
    "remote",
    "hyperlink",
    "url",
    "reference",
    "attached-template",
)
_EMBEDDED_MARKERS = (
    "embedded",
    "object",
    "media",
    "attachment",
    "nested-archive",
    "container",
)


@dataclass(frozen=True, slots=True)
class StructuralValidation:
    format_id: str
    valid: bool
    detected: bool
    truncated: bool
    malformed: bool
    errors: tuple[Finding, ...]
    warnings: tuple[Finding, ...]

    @property
    def error_codes(self) -> tuple[str, ...]:
        return tuple(finding.code for finding in self.errors)

    @property
    def warning_codes(self) -> tuple[str, ...]:
        return tuple(finding.code for finding in self.warnings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_id": self.format_id,
            "valid": self.valid,
            "detected": self.detected,
            "truncated": self.truncated,
            "malformed": self.malformed,
            "errors": [finding.to_dict() for finding in self.errors],
            "warnings": [finding.to_dict() for finding in self.warnings],
            "error_codes": list(self.error_codes),
            "warning_codes": list(self.warning_codes),
        }


@dataclass(frozen=True, slots=True)
class SecurityAssessment:
    observations: tuple[Finding, ...]
    inventory: EmbeddedInventory
    polyglots: PolyglotReport
    active_content: bool
    external_references: bool
    embedded_content: bool
    suspicious_embedded: bool
    risk_level: str

    @property
    def codes(self) -> tuple[str, ...]:
        return tuple(finding.code for finding in self.observations)

    def to_dict(self) -> dict[str, Any]:
        return {
            "observations": [finding.to_dict() for finding in self.observations],
            "codes": list(self.codes),
            "inventory": self.inventory.to_dict(),
            "polyglots": self.polyglots.to_dict(),
            "active_content": self.active_content,
            "external_references": self.external_references,
            "embedded_content": self.embedded_content,
            "suspicious_embedded": self.suspicious_embedded,
            "risk_level": self.risk_level,
        }


@dataclass(frozen=True, slots=True)
class FormatValidationResult:
    format_id: str
    name: str
    structural: StructuralValidation
    security: SecurityAssessment
    report: InspectionReport

    @property
    def valid(self) -> bool:
        return self.structural.valid

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_id": self.format_id,
            "name": self.name,
            "valid": self.valid,
            "structural": self.structural.to_dict(),
            "security": self.security.to_dict(),
            "report": self.report.to_dict(),
        }


def _matches(code: str, markers: tuple[str, ...]) -> bool:
    lowered = code.lower()
    return any(marker in lowered for marker in markers)


def _is_truncated(report: InspectionReport) -> bool:
    for finding in report.findings:
        lowered = f"{finding.code} {finding.message}".lower()
        if any(
            marker in lowered
            for marker in ("truncat", "missing-iend", "missing-eoi", "short payload")
        ):
            return True
    return False


def _security_with_polyglots(
    report: InspectionReport,
    inventory: EmbeddedInventory,
    polyglots: PolyglotReport,
) -> SecurityAssessment:
    observations = tuple(
        finding
        for finding in report.findings
        if _matches(finding.code, _ACTIVE_MARKERS)
        or _matches(finding.code, _EXTERNAL_MARKERS)
        or _matches(finding.code, _EMBEDDED_MARKERS)
    )
    active = any(_matches(finding.code, _ACTIVE_MARKERS) for finding in report.findings)
    external = any(_matches(finding.code, _EXTERNAL_MARKERS) for finding in report.findings)
    embedded = bool(inventory.items) or any(
        _matches(finding.code, _EMBEDDED_MARKERS) for finding in report.findings
    )
    suspicious = inventory.suspicious_count > 0
    if (
        any(
            item.suspicious and item.kind in {"executable", "macro", "script"}
            for item in inventory.items
        )
        or polyglots.is_polyglot
        or (active and external)
        or suspicious
    ):
        risk = "high"
    elif active or external or embedded:
        risk = "medium"
    elif observations:
        risk = "low"
    else:
        risk = "none"
    return SecurityAssessment(
        observations=observations,
        inventory=inventory,
        polyglots=polyglots,
        active_content=active,
        external_references=external,
        embedded_content=embedded,
        suspicious_embedded=suspicious,
        risk_level=risk,
    )


def validate_bytes(
    data: bytes,
    *,
    format_id: str | None = None,
    limits: InspectionLimits | None = None,
) -> FormatValidationResult:
    report = inspect_bytes(data, format_id=format_id, limits=limits)
    return FormatValidationResult(
        format_id=report.format_id,
        name=report.name,
        structural=StructuralValidation(
            format_id=report.format_id,
            valid=report.valid,
            detected=report.detected,
            truncated=_is_truncated(report),
            malformed=bool(report.errors),
            errors=report.errors,
            warnings=report.warnings,
        ),
        security=_security_with_polyglots(report, build_inventory(report), scan_polyglots(data)),
        report=report,
    )


def validate_file(
    path: str | Path,
    *,
    format_id: str | None = None,
    limits: InspectionLimits | None = None,
) -> FormatValidationResult:
    effective = limits or InspectionLimits()
    report = inspect_file(path, format_id=format_id, limits=effective)
    payload = Path(path).read_bytes()
    return FormatValidationResult(
        format_id=report.format_id,
        name=report.name,
        structural=StructuralValidation(
            format_id=report.format_id,
            valid=report.valid,
            detected=report.detected,
            truncated=_is_truncated(report),
            malformed=bool(report.errors),
            errors=report.errors,
            warnings=report.warnings,
        ),
        security=_security_with_polyglots(report, build_inventory(report), scan_polyglots(payload)),
        report=report,
    )
