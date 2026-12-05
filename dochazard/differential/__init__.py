from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from dochazard.core.loader import LoadedPdf
from dochazard.formats.models import InspectionReport
from dochazard.processors.base import NormalizedProcessorResult, ProcessorResult

__all__ = [
    "DifferentialResult",
    "compare_diagnostics",
    "compare_inspection_reports",
    "compare_metadata",
    "compare_normalised_results",
    "compare_processor_results",
    "compare_structure_maps",
    "compare_structures",
]


@dataclass(frozen=True, slots=True)
class DifferentialResult:
    status: str
    differences: tuple[str, ...] = field(default_factory=tuple)
    evidence: tuple[dict[str, Any], ...] = field(default_factory=tuple)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "differences": list(self.differences),
            "evidence": [dict(item) for item in self.evidence],
        }


def _flatten(value: Any, prefix: str, target: dict[str, str]) -> None:
    if isinstance(value, Mapping):
        if not value:
            target[prefix] = "{}"
            return
        for key, item in value.items():
            _flatten(item, f"{prefix}.{key}" if prefix else str(key), target)
        return
    if isinstance(value, (list, tuple)):
        if not value:
            target[prefix] = "[]"
            return
        target[f"{prefix}.length"] = str(len(value))
        for index, item in enumerate(value):
            _flatten(item, f"{prefix}[{index}]", target)
        return
    target[prefix] = repr(value)


def _compare_mappings(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    *,
    label: str,
    difference: str,
) -> DifferentialResult:
    left_flat: dict[str, str] = {}
    right_flat: dict[str, str] = {}
    _flatten(left, "", left_flat)
    _flatten(right, "", right_flat)
    keys = sorted(set(left_flat) | set(right_flat))
    differences: list[str] = []
    evidence: list[dict[str, Any]] = []
    for key in keys:
        left_value = left_flat.get(key)
        right_value = right_flat.get(key)
        if left_value == right_value:
            continue
        differences.append(f"{difference}:{key or label}")
        evidence.append(
            {
                "label": label,
                "key": key,
                "left": left_value,
                "right": right_value,
            }
        )
    return DifferentialResult(
        status="equivalent" if not differences else "different",
        differences=tuple(differences),
        evidence=tuple(evidence),
    )


def _compare_sequences(
    left: Sequence[str],
    right: Sequence[str],
    *,
    difference: str,
) -> tuple[list[str], list[dict[str, Any]]]:
    left_items = tuple(sorted(left))
    right_items = tuple(sorted(right))
    if left_items == right_items:
        return [], []
    return (
        [difference],
        [{"left": list(left_items), "right": list(right_items)}],
    )


def compare_processor_results(results: tuple[ProcessorResult, ...]) -> DifferentialResult:
    differences: list[str] = []
    ordered = sorted(results, key=lambda item: (item.name, item.operation))
    signatures = [
        (
            item.name,
            item.operation,
            item.returncode,
            item.stdout,
            item.stderr,
            item.timed_out,
            item.output_exceeded,
            item.available,
        )
        for item in ordered
    ]
    if len(set(signatures)) > 1:
        differences.append("processor-results-differ")
    evidence: list[dict[str, Any]] = [{"results": signatures}]
    return DifferentialResult(
        status="equivalent" if not differences else "different",
        differences=tuple(differences),
        evidence=tuple(evidence),
    )


def compare_metadata(left: Mapping[str, Any], right: Mapping[str, Any]) -> DifferentialResult:
    return _compare_mappings(
        left,
        right,
        label="metadata",
        difference="metadata-differs",
    )


def compare_structure_maps(left: Mapping[str, Any], right: Mapping[str, Any]) -> DifferentialResult:
    return _compare_mappings(
        left,
        right,
        label="structure",
        difference="structure-differs",
    )


def compare_diagnostics(
    left_errors: Sequence[str],
    left_warnings: Sequence[str],
    right_errors: Sequence[str],
    right_warnings: Sequence[str],
) -> DifferentialResult:
    differences: list[str] = []
    evidence: list[dict[str, Any]] = []
    for left, right, code in (
        (left_errors, right_errors, "errors-differ"),
        (left_warnings, right_warnings, "warnings-differ"),
    ):
        found, items = _compare_sequences(left, right, difference=code)
        differences.extend(found)
        evidence.extend(items)
    return DifferentialResult(
        status="equivalent" if not differences else "different",
        differences=tuple(differences),
        evidence=tuple(evidence),
    )


def compare_normalised_results(
    left: NormalizedProcessorResult, right: NormalizedProcessorResult
) -> DifferentialResult:
    differences: list[str] = []
    evidence: list[dict[str, Any]] = []
    scalar_fields = (
        ("name", left.name, right.name, "name-differs"),
        ("operation", left.operation, right.operation, "operation-differs"),
        ("format_id", left.format_id, right.format_id, "format-differs"),
        ("version", left.version, right.version, "version-differs"),
        ("status", left.status, right.status, "status-differs"),
        ("returncode", left.returncode, right.returncode, "returncode-differs"),
        ("available", left.available, right.available, "availability-differs"),
        ("timed_out", left.timed_out, right.timed_out, "timeout-differs"),
        (
            "output_exceeded",
            left.output_exceeded,
            right.output_exceeded,
            "output-limit-differs",
        ),
    )
    for name, left_value, right_value, code in scalar_fields:
        if left_value != right_value:
            differences.append(code)
            evidence.append({"field": name, "left": left_value, "right": right_value})
    for label, left_map, right_map, code in (
        ("metadata", left.metadata, right.metadata, "metadata-differs"),
        ("structure", left.structure, right.structure, "structure-differs"),
    ):
        branch = _compare_mappings(
            left_map,
            right_map,
            label=label,
            difference=code,
        )
        differences.extend(branch.differences)
        evidence.extend(branch.evidence)
    for left_values, right_values, code in (
        (left.errors, right.errors, "errors-differ"),
        (left.warnings, right.warnings, "warnings-differ"),
    ):
        found, items = _compare_sequences(left_values, right_values, difference=code)
        differences.extend(found)
        evidence.extend(items)
    return DifferentialResult(
        status="equivalent" if not differences else "different",
        differences=tuple(differences),
        evidence=tuple(evidence),
    )


def compare_inspection_reports(
    left: InspectionReport,
    right: InspectionReport,
) -> DifferentialResult:
    differences: list[str] = []
    evidence: list[dict[str, Any]] = []
    scalar_fields = (
        ("format", left.format_id, right.format_id, "format-differs"),
        ("detected", left.detected, right.detected, "detection-differs"),
        ("byte_length", left.byte_length, right.byte_length, "length-differs"),
        ("sha256", left.sha256, right.sha256, "hash-differs"),
        ("valid", left.valid, right.valid, "validity-differs"),
    )
    for name, left_value, right_value, code in scalar_fields:
        if left_value != right_value:
            differences.append(code)
            evidence.append({"field": name, "left": left_value, "right": right_value})
    for label, left_map, right_map, code in (
        ("metadata", left.metadata, right.metadata, "metadata-differs"),
        ("structure", left.structure, right.structure, "structure-differs"),
    ):
        branch = _compare_mappings(
            left_map,
            right_map,
            label=label,
            difference=code,
        )
        differences.extend(branch.differences)
        evidence.extend(branch.evidence)
    left_findings = tuple(finding.code for finding in left.findings)
    right_findings = tuple(finding.code for finding in right.findings)
    found, items = _compare_sequences(
        left_findings,
        right_findings,
        difference="findings-differ",
    )
    differences.extend(found)
    evidence.extend(items)
    left_entries = tuple(
        (entry.name, entry.size, entry.sha256, entry.flags) for entry in left.entries
    )
    right_entries = tuple(
        (entry.name, entry.size, entry.sha256, entry.flags) for entry in right.entries
    )
    if left_entries != right_entries:
        differences.append("entries-differ")
        evidence.append(
            {
                "left_entries": [list(item) for item in left_entries],
                "right_entries": [list(item) for item in right_entries],
            }
        )
    return DifferentialResult(
        status="equivalent" if not differences else "different",
        differences=tuple(differences),
        evidence=tuple(evidence),
    )


def compare_structures(left: LoadedPdf, right: LoadedPdf) -> DifferentialResult:
    differences: list[str] = []
    evidence: list[dict[str, Any]] = []
    if left.version != right.version:
        differences.append("version-differs")
    if left.root != right.root:
        differences.append("root-differs")
    if left.file_id != right.file_id:
        differences.append("file-id-differs")
    left_numbers = set(left.objects)
    right_numbers = set(right.objects)
    if left_numbers != right_numbers:
        differences.append("object-set-differs")
    for number in sorted(left_numbers & right_numbers):
        left_object = left.objects[number].value
        right_object = right.objects[number].value
        if left_object != right_object:
            differences.append(f"object-{number}-differs")
            evidence.append(
                {"object": number, "left": str(left_object), "right": str(right_object)}
            )
    return DifferentialResult(
        status="equivalent" if not differences else "different",
        differences=tuple(differences),
        evidence=tuple(evidence),
    )
