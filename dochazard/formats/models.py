from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

__all__ = [
    "ContainerEntry",
    "DetectionResult",
    "Finding",
    "FormatCapability",
    "FormatInfo",
    "InspectionLimits",
    "InspectionReport",
    "Severity",
    "SignalComparison",
    "compare_extension",
    "compare_mime",
    "normalise_extension",
]


class Severity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"


class FormatCapability(StrEnum):
    DETECT = "detect"
    INSPECT = "inspect"
    METADATA = "metadata"
    EMBEDDED_CONTENT = "embedded-content"
    CHECKSUM = "checksum"
    ARCHIVE = "archive"
    ACTIVE_CONTENT = "active-content"
    TRANSFORM = "transform"
    GENERATE = "generate"


def _positive(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _positive_float(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
        raise ValueError(f"{name} must be a positive number")
    return float(value)


@dataclass(frozen=True, slots=True)
class InspectionLimits:
    max_bytes: int = 50 * 1024 * 1024
    max_entries: int = 10_000
    max_depth: int = 32
    max_uncompressed_bytes: int = 256 * 1024 * 1024
    max_text_bytes: int = 8 * 1024 * 1024
    max_nesting: int = 4
    max_seconds: float = 30.0

    def __post_init__(self) -> None:
        for name in (
            "max_bytes",
            "max_entries",
            "max_depth",
            "max_uncompressed_bytes",
            "max_text_bytes",
            "max_nesting",
        ):
            _positive(getattr(self, name), name)
        _positive_float(self.max_seconds, "max_seconds")


@dataclass(frozen=True, slots=True)
class Finding:
    code: str
    message: str
    severity: Severity = Severity.INFO
    location: str | None = None
    details: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.code or not self.message:
            raise ValueError("findings need a code and message")
        if not isinstance(self.severity, Severity):
            raise TypeError("severity must be a Severity")

    @property
    def is_error(self) -> bool:
        return self.severity is Severity.ERROR

    @property
    def is_warning(self) -> bool:
        return self.severity is Severity.WARNING

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "severity": str(self.severity),
            "location": self.location,
            "details": dict(self.details),
        }


@dataclass(frozen=True, slots=True)
class ContainerEntry:
    name: str
    size: int = 0
    compressed_size: int | None = None
    media_type: str | None = None
    method: str | None = None
    crc32: int | None = None
    sha256: str | None = None
    encrypted: bool = False
    is_directory: bool = False
    flags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("container entries need a name")
        if self.size < 0:
            raise ValueError("entry size must not be negative")
        if self.compressed_size is not None and self.compressed_size < 0:
            raise ValueError("compressed size must not be negative")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "size": self.size,
            "compressed_size": self.compressed_size,
            "media_type": self.media_type,
            "method": self.method,
            "crc32": self.crc32,
            "sha256": self.sha256,
            "encrypted": self.encrypted,
            "is_directory": self.is_directory,
            "flags": list(self.flags),
        }


@dataclass(frozen=True, slots=True)
class DetectionResult:
    format_id: str
    name: str
    confidence: int
    evidence: str = ""

    def __post_init__(self) -> None:
        if not self.format_id or not self.name:
            raise ValueError("detection results need a format id and name")
        if not 0 <= self.confidence <= 100:
            raise ValueError("confidence must be between 0 and 100")

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_id": self.format_id,
            "name": self.name,
            "confidence": self.confidence,
            "evidence": self.evidence,
        }


@dataclass(frozen=True, slots=True)
class FormatInfo:
    format_id: str
    name: str
    extensions: tuple[str, ...]
    mime_types: tuple[str, ...]
    capabilities: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_id": self.format_id,
            "name": self.name,
            "extensions": list(self.extensions),
            "mime_types": list(self.mime_types),
            "capabilities": list(self.capabilities),
        }


@dataclass(frozen=True, slots=True)
class InspectionReport:
    format_id: str
    name: str
    detected: bool
    byte_length: int
    sha256: str
    metadata: Mapping[str, Any] = field(default_factory=dict)
    structure: Mapping[str, Any] = field(default_factory=dict)
    findings: tuple[Finding, ...] = ()
    entries: tuple[ContainerEntry, ...] = ()

    def __post_init__(self) -> None:
        if not self.format_id or not self.name:
            raise ValueError("inspection reports need a format id and name")
        if self.byte_length < 0:
            raise ValueError("byte_length must not be negative")

    @property
    def errors(self) -> tuple[Finding, ...]:
        return tuple(finding for finding in self.findings if finding.is_error)

    @property
    def warnings(self) -> tuple[Finding, ...]:
        return tuple(finding for finding in self.findings if finding.is_warning)

    @property
    def valid(self) -> bool:
        return not self.errors

    def to_dict(self) -> dict[str, Any]:
        return {
            "format_id": self.format_id,
            "name": self.name,
            "detected": self.detected,
            "byte_length": self.byte_length,
            "sha256": self.sha256,
            "valid": self.valid,
            "error_count": len(self.errors),
            "warning_count": len(self.warnings),
            "metadata": dict(self.metadata),
            "structure": dict(self.structure),
            "findings": [finding.to_dict() for finding in self.findings],
            "entries": [entry.to_dict() for entry in self.entries],
        }


@dataclass(frozen=True, slots=True)
class SignalComparison:
    detected_format: str | None
    extension: str | None
    extension_formats: tuple[str, ...]
    declared_mime: str | None
    mime_formats: tuple[str, ...]
    extension_matches: bool | None
    mime_matches: bool | None
    findings: tuple[Finding, ...] = ()

    @property
    def consistent(self) -> bool:
        return all(finding.severity is Severity.INFO for finding in self.findings)

    def to_dict(self) -> dict[str, Any]:
        return {
            "detected_format": self.detected_format,
            "extension": self.extension,
            "extension_formats": list(self.extension_formats),
            "declared_mime": self.declared_mime,
            "mime_formats": list(self.mime_formats),
            "extension_matches": self.extension_matches,
            "mime_matches": self.mime_matches,
            "consistent": self.consistent,
            "findings": [finding.to_dict() for finding in self.findings],
        }


def normalise_extension(extension: str | None) -> str | None:
    if extension is None:
        return None
    cleaned = extension.strip().lower()
    if not cleaned:
        return None
    if not cleaned.startswith("."):
        cleaned = f".{cleaned}"
    return cleaned


def compare_extension(extension: str | None, formats: set[str]) -> bool | None:
    if extension is None:
        return None
    return extension in formats


def compare_mime(mime_type: str | None, formats: set[str]) -> bool | None:
    if mime_type is None:
        return None
    return mime_type.strip().lower() in formats
