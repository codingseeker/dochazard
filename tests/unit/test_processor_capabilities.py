from __future__ import annotations

import pytest

from dochazard.differential import compare_normalised_results
from dochazard.processors import (
    ProcessorError,
    ProcessorResult,
    create_processor_manager,
    normalise_result,
)


def test_processor_specs_declare_formats_and_operations() -> None:
    manager = create_processor_manager()
    specs = manager.list()
    for spec in specs:
        assert spec.supported_formats
        assert spec.supported_operations
        assert spec.operations_for()
        assert spec.display_name
    names = {spec.name: spec for spec in specs}
    assert names["pdfinfo"].supported_formats == ("pdf",)
    assert "png" in names["exiftool"].supported_formats
    assert "docx" in names["unzip"].supported_formats
    assert "tar" in names["tar"].supported_formats
    assert "gzip" in names["gzip"].supported_formats
    assert "file" in names


def test_processor_capability_discovery() -> None:
    manager = create_processor_manager()
    capabilities = manager.capabilities()
    assert capabilities["processors"]
    formats = capabilities["formats"]
    assert {"pdf", "png", "docx", "tar", "gzip"} <= set(formats)
    assert formats["pdf"]["processors"]
    assert formats["png"]["operations"]
    coverage = manager.format_coverage()
    assert "pdfinfo" in coverage["pdf"]
    assert "exiftool" in coverage["png"]
    assert "unzip" in coverage["epub"]
    assert manager.specs_for_format("png")
    assert manager.operations_for("png")


def test_processor_compatibility_matrix() -> None:
    manager = create_processor_manager()
    matrix = manager.compatibility_matrix(["pdf", "png", "docx"])
    assert matrix["format_count"] == 3
    entries = matrix["formats"]
    assert set(entries) == {"pdf", "png", "docx"}
    assert "qpdf" in entries["pdf"]
    assert "exiftool" in entries["png"]
    assert "unzip" in entries["docx"]
    assert entries["pdf"]["qpdf"]["operations"] == ["check"]
    assert entries["pdf"]["qpdf"]["version"] is None


def test_processor_operation_and_format_validation() -> None:
    manager = create_processor_manager()
    with pytest.raises(ProcessorError):
        manager.run("pdfinfo", "/tmp/opencode/sample.bin", "missing", format_id="pdf")
    with pytest.raises(ProcessorError):
        manager.run("pdfinfo", "/tmp/opencode/sample.bin", "info", format_id="png")
    with pytest.raises(ProcessorError):
        manager.run("missing-tool", "/tmp/opencode/sample.bin", "info")


def test_normalised_results_classify_status() -> None:
    ok = ProcessorResult(
        name="pdfinfo",
        operation="info",
        returncode=0,
        stdout="Pages: 1\nTitle: Sample\n",
        stderr="",
        timed_out=False,
        output_exceeded=False,
        available=True,
        format_id="pdf",
        version="pdfinfo version 1.0",
    )
    normalized = normalise_result(ok)
    assert normalized.status == "ok"
    assert normalized.successful
    assert normalized.metadata["Pages"] == "1"
    assert normalized.metadata["Title"] == "Sample"
    assert normalized.structure["stdout_lines"] == 2

    missing = normalise_result(
        ProcessorResult(
            name="qpdf",
            operation="check",
            returncode=127,
            stdout="",
            stderr="missing",
            timed_out=False,
            output_exceeded=False,
            available=False,
        )
    )
    assert missing.status == "unavailable"
    assert "unavailable" in missing.errors

    timeout = normalise_result(
        ProcessorResult(
            name="qpdf",
            operation="check",
            returncode=124,
            stdout="",
            stderr="timeout",
            timed_out=True,
            output_exceeded=False,
            available=True,
        )
    )
    assert timeout.status == "timeout"
    assert "timeout" in timeout.errors

    limit = normalise_result(
        ProcessorResult(
            name="qpdf",
            operation="check",
            returncode=0,
            stdout="x",
            stderr="",
            timed_out=False,
            output_exceeded=True,
            available=True,
        )
    )
    assert limit.status == "output-limit"
    assert "output-limit" in limit.warnings


def test_normalised_result_comparison_reports_differences() -> None:
    base = normalise_result(
        ProcessorResult(
            name="pdfinfo",
            operation="info",
            returncode=0,
            stdout="Pages: 1\n",
            stderr="",
            timed_out=False,
            output_exceeded=False,
            available=True,
            format_id="pdf",
            version="1.0",
        )
    )
    changed = normalise_result(
        ProcessorResult(
            name="pdfinfo",
            operation="info",
            returncode=0,
            stdout="Pages: 2\n",
            stderr="",
            timed_out=False,
            output_exceeded=False,
            available=True,
            format_id="pdf",
            version="1.0",
        )
    )
    comparison = compare_normalised_results(base, changed)
    assert comparison.status == "different"
    assert "metadata-differs:Pages" in comparison.differences
    assert compare_normalised_results(base, base).status == "equivalent"
