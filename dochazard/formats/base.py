from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Protocol, runtime_checkable

from dochazard.formats.models import (
    ContainerEntry,
    Finding,
    FormatCapability,
    FormatInfo,
    InspectionLimits,
    InspectionReport,
    Severity,
)

__all__ = [
    "BaseFormatAdapter",
    "FormatAdapter",
    "FormatInspectionError",
    "check_payload",
    "error",
    "info",
    "report_for",
    "warning",
]


class FormatInspectionError(ValueError):
    pass


@runtime_checkable
class FormatAdapter(Protocol):
    format_id: str
    name: str
    extensions: tuple[str, ...]
    mime_types: tuple[str, ...]
    capabilities: frozenset[FormatCapability]

    def sniff(self, data: bytes) -> int: ...

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport: ...

    def info(self) -> FormatInfo: ...


class BaseFormatAdapter:
    format_id = ""
    name = ""
    extensions: tuple[str, ...] = ()
    mime_types: tuple[str, ...] = ()
    capabilities: frozenset[FormatCapability] = frozenset(
        {FormatCapability.DETECT, FormatCapability.INSPECT}
    )

    def sniff(self, data: bytes) -> int:
        return 0

    def inspect(
        self,
        data: bytes,
        *,
        limits: InspectionLimits | None = None,
    ) -> InspectionReport:
        raise NotImplementedError

    def info(self) -> FormatInfo:
        return FormatInfo(
            format_id=self.format_id,
            name=self.name,
            extensions=tuple(self.extensions),
            mime_types=tuple(self.mime_types),
            capabilities=tuple(sorted(str(capability) for capability in self.capabilities)),
        )


def check_payload(data: bytes, limits: InspectionLimits) -> bytes:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    payload = bytes(data)
    if not payload:
        raise FormatInspectionError("payload is empty")
    if len(payload) > limits.max_bytes:
        raise FormatInspectionError(f"payload is {len(payload)} bytes; limit is {limits.max_bytes}")
    return payload


def report_for(
    adapter: BaseFormatAdapter,
    data: bytes,
    *,
    detected: bool,
    metadata: Mapping[str, object] | None = None,
    structure: Mapping[str, object] | None = None,
    findings: list[Finding] | tuple[Finding, ...] = (),
    entries: tuple[ContainerEntry, ...] = (),
) -> InspectionReport:
    return InspectionReport(
        format_id=adapter.format_id,
        name=adapter.name,
        detected=detected,
        byte_length=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        metadata=dict(metadata or {}),
        structure=dict(structure or {}),
        findings=tuple(findings),
        entries=entries,
    )


def error(code: str, message: str, *, location: str | None = None) -> Finding:
    return Finding(code=code, message=message, severity=Severity.ERROR, location=location)


def warning(code: str, message: str, *, location: str | None = None) -> Finding:
    return Finding(code=code, message=message, severity=Severity.WARNING, location=location)


def info(code: str, message: str, *, location: str | None = None) -> Finding:
    return Finding(code=code, message=message, severity=Severity.INFO, location=location)
