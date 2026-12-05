from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Protocol

__all__ = [
    "NormalizedProcessorResult",
    "ProcessorAdapter",
    "ProcessorError",
    "ProcessorOperation",
    "ProcessorResult",
    "ProcessorSpec",
    "normalise_result",
]


class ProcessorError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ProcessorOperation:
    name: str
    format_id: str
    description: str = ""
    output_kind: str = "text"

    def __post_init__(self) -> None:
        if not self.name or not self.format_id:
            raise ValueError("processor operations need a name and format id")

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "format_id": self.format_id,
            "description": self.description,
            "output_kind": self.output_kind,
        }


@dataclass(frozen=True, slots=True)
class ProcessorSpec:
    name: str
    executable: str
    supported_operations: tuple[str, ...]
    timeout_seconds: float = 30.0
    max_output_bytes: int = 1024 * 1024
    display_name: str = ""
    supported_formats: tuple[str, ...] = ("pdf",)
    version_arguments: tuple[str, ...] = ("--version",)
    operations: tuple[ProcessorOperation, ...] = ()

    def __post_init__(self) -> None:
        for field_name in ("name", "executable"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if not self.supported_operations:
            raise ValueError("a processor needs at least one operation")
        if not self.supported_formats:
            raise ValueError("a processor needs at least one supported format")
        if (
            isinstance(self.timeout_seconds, bool)
            or not isinstance(self.timeout_seconds, (int, float))
            or self.timeout_seconds <= 0
        ):
            raise ValueError("timeout_seconds must be positive")
        if (
            isinstance(self.max_output_bytes, bool)
            or not isinstance(self.max_output_bytes, int)
            or self.max_output_bytes < 1
        ):
            raise ValueError("max_output_bytes must be a positive integer")
        if not self.display_name:
            object.__setattr__(self, "display_name", self.name)

    def supports_format(self, format_id: str) -> bool:
        return format_id in self.supported_formats

    def operations_for(self, format_id: str | None = None) -> tuple[ProcessorOperation, ...]:
        if self.operations:
            selected = self.operations
        else:
            selected = tuple(
                ProcessorOperation(name, supported)
                for supported in self.supported_formats
                for name in self.supported_operations
            )
        if format_id is None:
            return selected
        return tuple(operation for operation in selected if operation.format_id == format_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "executable": self.executable,
            "supported_operations": list(self.supported_operations),
            "supported_formats": list(self.supported_formats),
            "operations": [operation.to_dict() for operation in self.operations_for()],
            "timeout_seconds": self.timeout_seconds,
            "max_output_bytes": self.max_output_bytes,
            "version_arguments": list(self.version_arguments),
        }


@dataclass(frozen=True, slots=True)
class ProcessorResult:
    name: str
    operation: str
    returncode: int
    stdout: str
    stderr: str
    timed_out: bool
    output_exceeded: bool
    available: bool
    format_id: str | None = None
    version: str | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)
    structure: Mapping[str, Any] = field(default_factory=dict)
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    duration_seconds: float = 0.0

    @property
    def normalized(self) -> NormalizedProcessorResult:
        return normalise_result(self)

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "operation": self.operation,
            "format_id": self.format_id,
            "version": self.version,
            "returncode": self.returncode,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "timed_out": self.timed_out,
            "output_exceeded": self.output_exceeded,
            "available": self.available,
            "metadata": dict(self.metadata),
            "structure": dict(self.structure),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "duration_seconds": self.duration_seconds,
        }


@dataclass(frozen=True, slots=True)
class NormalizedProcessorResult:
    name: str
    operation: str
    format_id: str | None
    version: str | None
    status: str
    returncode: int
    available: bool
    timed_out: bool
    output_exceeded: bool
    metadata: Mapping[str, Any]
    structure: Mapping[str, Any]
    errors: tuple[str, ...]
    warnings: tuple[str, ...]
    duration_seconds: float

    @property
    def successful(self) -> bool:
        return self.status == "ok"

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "operation": self.operation,
            "format_id": self.format_id,
            "version": self.version,
            "status": self.status,
            "returncode": self.returncode,
            "available": self.available,
            "timed_out": self.timed_out,
            "output_exceeded": self.output_exceeded,
            "metadata": dict(self.metadata),
            "structure": dict(self.structure),
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "duration_seconds": self.duration_seconds,
        }


def _parse_key_values(text: str) -> dict[str, str]:
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith(("#", "=", "|")):
            continue
        for separator in (":", "="):
            if separator in line:
                key, value = line.split(separator, 1)
                key = key.strip()
                value = value.strip()
                if key and value and len(key) <= 64:
                    values.setdefault(key, value)
                break
    return values


def normalise_result(result: ProcessorResult) -> NormalizedProcessorResult:
    errors = list(result.errors)
    warnings = list(result.warnings)
    if result.timed_out:
        errors.append("timeout")
        status = "timeout"
    elif not result.available:
        errors.append("unavailable")
        status = "unavailable"
    elif result.output_exceeded:
        warnings.append("output-limit")
        status = "output-limit"
    elif result.returncode != 0:
        errors.append(f"returncode:{result.returncode}")
        status = "error"
    else:
        status = "ok"
    metadata = dict(result.metadata)
    if not metadata:
        metadata.update(_parse_key_values(result.stdout))
    structure = dict(result.structure)
    structure.setdefault("stdout_lines", len(result.stdout.splitlines()))
    structure.setdefault("stderr_lines", len(result.stderr.splitlines()))
    structure.setdefault("stdout_bytes", len(result.stdout.encode("utf-8")))
    structure.setdefault("stderr_bytes", len(result.stderr.encode("utf-8")))
    return NormalizedProcessorResult(
        name=result.name,
        operation=result.operation,
        format_id=result.format_id,
        version=result.version,
        status=status,
        returncode=result.returncode,
        available=result.available,
        timed_out=result.timed_out,
        output_exceeded=result.output_exceeded,
        metadata=metadata,
        structure=structure,
        errors=tuple(dict.fromkeys(errors)),
        warnings=tuple(dict.fromkeys(warnings)),
        duration_seconds=result.duration_seconds,
    )


class ProcessorAdapter(Protocol):
    spec: ProcessorSpec

    def check(self) -> bool: ...

    def supports(self, format_id: str) -> bool: ...

    def operations_for(self, format_id: str | None = None) -> tuple[ProcessorOperation, ...]: ...

    def version(self) -> str | None: ...

    def run(
        self, path: str, operation: str, *, format_id: str | None = None
    ) -> ProcessorResult: ...
