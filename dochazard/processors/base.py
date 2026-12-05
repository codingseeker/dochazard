from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

__all__ = ["ProcessorAdapter", "ProcessorError", "ProcessorResult", "ProcessorSpec"]


class ProcessorError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class ProcessorSpec:
    name: str
    executable: str
    supported_operations: tuple[str, ...]
    timeout_seconds: float = 30.0
    max_output_bytes: int = 1024 * 1024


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


class ProcessorAdapter(Protocol):
    spec: ProcessorSpec

    def check(self) -> bool: ...

    def run(self, path: str, operation: str) -> ProcessorResult: ...
