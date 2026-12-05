from __future__ import annotations

from dochazard.processors.adapters import (
    MutoolAdapter,
    PdfInfoAdapter,
    PdftotextAdapter,
    ProcessorAdapter,
    QpdfAdapter,
)
from dochazard.processors.base import ProcessorError, ProcessorResult, ProcessorSpec

__all__ = ["ProcessorManager", "create_processor_manager"]


def create_processor_manager() -> ProcessorManager:
    manager = ProcessorManager()
    manager.register(QpdfAdapter())
    manager.register(PdfInfoAdapter())
    manager.register(PdftotextAdapter())
    manager.register(MutoolAdapter())
    return manager


class ProcessorManager:
    def __init__(self) -> None:
        self._adapters: dict[str, ProcessorAdapter] = {}

    def register(self, adapter: ProcessorAdapter) -> None:
        self._adapters[adapter.spec.name] = adapter

    def list(self) -> tuple[ProcessorSpec, ...]:
        return tuple(adapter.spec for adapter in self._adapters.values())

    def check(self, name: str) -> bool:
        adapter = self._adapters.get(name)
        if adapter is None:
            return False
        return adapter.check()

    def adapter_for(self, name: str) -> ProcessorAdapter | None:
        return self._adapters.get(name)

    def run(self, name: str, path: str, operation: str) -> ProcessorResult:
        adapter = self._adapters.get(name)
        if adapter is None:
            raise ProcessorError(f"unknown processor: {name}")
        return adapter.run(path, operation)
