from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from dochazard.core.loader import LoadedPdf
from dochazard.processors.base import ProcessorResult

__all__ = ["DifferentialResult", "compare_processor_results", "compare_structures"]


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
