from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from dochazard.processors.adapters import (
    ExifToolAdapter,
    FileAdapter,
    GzipAdapter,
    IdentifyAdapter,
    MutoolAdapter,
    PdfInfoAdapter,
    PdftotextAdapter,
    ProcessorAdapter,
    QpdfAdapter,
    TarAdapter,
    UnzipAdapter,
)
from dochazard.processors.base import (
    NormalizedProcessorResult,
    ProcessorError,
    ProcessorOperation,
    ProcessorResult,
    ProcessorSpec,
    normalise_result,
)

__all__ = ["ProcessorManager", "create_processor_manager"]


def create_processor_manager() -> ProcessorManager:
    manager = ProcessorManager()
    manager.register(QpdfAdapter())
    manager.register(PdfInfoAdapter())
    manager.register(PdftotextAdapter())
    manager.register(MutoolAdapter())
    manager.register(ExifToolAdapter())
    manager.register(IdentifyAdapter())
    manager.register(UnzipAdapter())
    manager.register(TarAdapter())
    manager.register(GzipAdapter())
    manager.register(FileAdapter())
    return manager


class ProcessorManager:
    def __init__(self) -> None:
        self._adapters: dict[str, ProcessorAdapter] = {}

    def register(self, adapter: ProcessorAdapter) -> None:
        self._adapters[adapter.spec.name] = adapter

    def list(self) -> tuple[ProcessorSpec, ...]:
        return tuple(adapter.spec for adapter in self._adapters.values())

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._adapters))

    def specs_for_format(self, format_id: str) -> tuple[ProcessorSpec, ...]:
        return tuple(
            adapter.spec for adapter in self._adapters.values() if adapter.supports(format_id)
        )

    def operations_for(
        self, format_id: str | None = None
    ) -> dict[str, tuple[ProcessorOperation, ...]]:
        return {
            name: adapter.operations_for(format_id)
            for name, adapter in sorted(self._adapters.items())
            if format_id is None or adapter.supports(format_id)
        }

    def check(self, name: str) -> bool:
        adapter = self._adapters.get(name)
        if adapter is None:
            return False
        return adapter.check()

    def check_all(self) -> dict[str, bool]:
        return {name: adapter.check() for name, adapter in sorted(self._adapters.items())}

    def version(self, name: str) -> str | None:
        adapter = self._adapters.get(name)
        if adapter is None:
            return None
        return adapter.version()

    def adapter_for(self, name: str) -> ProcessorAdapter | None:
        return self._adapters.get(name)

    def run(
        self,
        name: str,
        path: str,
        operation: str,
        *,
        format_id: str | None = None,
    ) -> ProcessorResult:
        adapter = self._adapters.get(name)
        if adapter is None:
            raise ProcessorError(f"unknown processor: {name}")
        return adapter.run(path, operation, format_id=format_id)

    def normalize(
        self,
        name: str,
        path: str,
        operation: str,
        *,
        format_id: str | None = None,
    ) -> NormalizedProcessorResult:
        return normalise_result(self.run(name, path, operation, format_id=format_id))

    def format_coverage(self) -> dict[str, tuple[str, ...]]:
        formats: dict[str, set[str]] = {}
        for name, adapter in self._adapters.items():
            for format_id in adapter.spec.supported_formats:
                formats.setdefault(format_id, set()).add(name)
        return {
            format_id: tuple(sorted(processors))
            for format_id, processors in sorted(formats.items())
        }

    def capabilities(self) -> dict[str, Any]:
        coverage = self.format_coverage()
        return {
            "processors": [spec.to_dict() for spec in self.list()],
            "formats": {
                format_id: {
                    "processors": list(processors),
                    "operations": {
                        processor: [
                            operation.to_dict()
                            for operation in self._adapters[processor].operations_for(format_id)
                        ]
                        for processor in processors
                    },
                }
                for format_id, processors in coverage.items()
            },
        }

    def compatibility_matrix(
        self,
        format_ids: Iterable[str] | None = None,
        *,
        include_versions: bool = False,
    ) -> dict[str, Any]:
        coverage = self.format_coverage()
        selected = sorted(coverage) if format_ids is None else list(dict.fromkeys(format_ids))
        matrix: dict[str, Any] = {}
        for format_id in selected:
            entries: dict[str, Any] = {}
            for name in coverage.get(format_id, ()):
                adapter = self._adapters[name]
                entries[name] = {
                    "available": adapter.check(),
                    "version": adapter.version() if include_versions else None,
                    "operations": [
                        operation.name for operation in adapter.operations_for(format_id)
                    ],
                }
            matrix[format_id] = entries
        return {
            "formats": matrix,
            "processor_count": len(self._adapters),
            "format_count": len(selected),
        }
