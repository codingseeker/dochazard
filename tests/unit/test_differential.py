from __future__ import annotations

from dochazard.core.loader import load_pdf
from dochazard.differential import compare_processor_results, compare_structures
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.processors.base import ProcessorResult


def _result(name: str, returncode: int) -> ProcessorResult:
    return ProcessorResult(
        name=name,
        operation="info",
        returncode=returncode,
        stdout="",
        stderr="",
        timed_out=False,
        output_exceeded=False,
        available=True,
    )


def test_processor_comparison_reports_equivalent_results() -> None:
    comparison = compare_processor_results((_result("pdfinfo", 0), _result("pdfinfo", 0)))
    assert comparison.status == "equivalent"
    assert comparison.differences == ()


def test_processor_comparison_reports_different_results() -> None:
    comparison = compare_processor_results((_result("pdfinfo", 0), _result("pdfinfo", 1)))
    assert comparison.status == "different"
    assert comparison.differences == ("processor-results-differ",)


def test_structure_comparison_reports_equivalent_documents() -> None:
    source = generate_minimal_pdf(DocumentSpec(seed=1))
    comparison = compare_structures(load_pdf(source), load_pdf(source))
    assert comparison.status == "equivalent"
    assert comparison.differences == ()
