from __future__ import annotations

from dochazard.processors import ProcessorManager, create_processor_manager
from dochazard.processors.base import ProcessorError


def test_processor_manager_lists_builtin_adapters() -> None:
    manager = create_processor_manager()
    specs = manager.list()
    assert {spec.name for spec in specs} == {"qpdf", "pdfinfo", "pdftotext", "mutool"}


def test_processor_manager_check_reports_missing_executable() -> None:
    manager = create_processor_manager()
    assert manager.check("mutool") is False
    assert manager.check("pdfinfo") is True


def test_processor_manager_rejects_unknown_processor() -> None:
    manager = create_processor_manager()
    try:
        manager.run("missing-processor", "/tmp/opencode/dh-final/pdf-action-001.pdf", "info")
        raise AssertionError("expected ProcessorError")
    except ProcessorError:
        pass
