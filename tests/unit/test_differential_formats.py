from __future__ import annotations

from dochazard.differential import (
    compare_diagnostics,
    compare_inspection_reports,
    compare_metadata,
    compare_structure_maps,
)
from dochazard.formats import validate_bytes
from dochazard.testing import apply_format_transform, fixture_for, mutate


def test_metadata_comparison() -> None:
    equal = compare_metadata({"pages": 1, "title": "x"}, {"pages": 1, "title": "x"})
    assert equal.status == "equivalent"
    assert equal.differences == ()
    different = compare_metadata({"pages": 1}, {"pages": 2})
    assert different.status == "different"
    assert "metadata-differs:pages" in different.differences
    assert different.evidence[0]["key"] == "pages"


def test_structure_comparison_handles_nested_values() -> None:
    left = {"entries": [{"name": "a"}], "count": 1}
    right = {"entries": [{"name": "b"}], "count": 1}
    comparison = compare_structure_maps(left, right)
    assert comparison.status == "different"
    assert any("structure-differs" in difference for difference in comparison.differences)
    assert compare_structure_maps(left, left).status == "equivalent"


def test_diagnostics_comparison() -> None:
    equal = compare_diagnostics(("a",), ("b",), ("a",), ("b",))
    assert equal.status == "equivalent"
    different = compare_diagnostics(("a",), ("b",), ("c",), ("d",))
    assert set(different.differences) == {"errors-differ", "warnings-differ"}


def test_inspection_report_comparison() -> None:
    source = fixture_for("html")
    baseline = validate_bytes(source, format_id="html").report
    same = validate_bytes(source, format_id="html").report
    assert compare_inspection_reports(baseline, same).status == "equivalent"
    changed = validate_bytes(
        mutate(source, "html-script", format_id="html"),
        format_id="html",
    ).report
    comparison = compare_inspection_reports(baseline, changed)
    assert comparison.status == "different"
    assert "length-differs" in comparison.differences
    assert "hash-differs" in comparison.differences
    assert "findings-differ" in comparison.differences


def test_reproducible_discrepancy_fixtures() -> None:
    source = fixture_for("xml")
    changed = apply_format_transform(source, "xml-add-comment", format_id="xml")
    first = compare_inspection_reports(
        validate_bytes(source, format_id="xml").report,
        validate_bytes(changed, format_id="xml").report,
    )
    second = compare_inspection_reports(
        validate_bytes(source, format_id="xml").report,
        validate_bytes(changed, format_id="xml").report,
    )
    assert first.to_dict() == second.to_dict()
    assert first.status == "different"
