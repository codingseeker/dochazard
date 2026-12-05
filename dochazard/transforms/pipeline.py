from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from dochazard.core.loader import load_pdf
from dochazard.core.validation import ValidationResult, validate_pdf_bytes
from dochazard.transforms.base import Transformation, TransformState
from dochazard.utils.hashing import sha256_bytes

__all__ = ["PipelineResult", "apply_pipeline", "expected_validity"]


@dataclass(frozen=True, slots=True)
class PipelineResult:
    data: bytes
    transformation_ids: tuple[str, ...]
    seed: int
    expected_validity: str
    validity_status: str
    semantic_equivalence_expected: bool
    input_sha256: str
    output_sha256: str
    validation: ValidationResult | None
    notes: tuple[str, ...] = ()

    @property
    def success(self) -> bool:
        return self.validity_status in {"verified-valid", "verified-invalid"}

    def to_dict(self) -> dict[str, Any]:
        return {
            "transformations": list(self.transformation_ids),
            "seed": self.seed,
            "expected_validity": self.expected_validity,
            "validity_status": self.validity_status,
            "semantic_equivalence_expected": self.semantic_equivalence_expected,
            "input_sha256": self.input_sha256,
            "output_sha256": self.output_sha256,
            "size": len(self.data),
            "validation": self.validation.to_dict() if self.validation else None,
            "notes": list(self.notes),
        }


def expected_validity(transformations: Sequence[Transformation]) -> str:
    expectations = [item.manifest.validity_expected for item in transformations]
    if any(expectation == "invalid" for expectation in expectations):
        return "invalid"
    if expectations and all(expectation == "valid" for expectation in expectations):
        return "valid"
    return "input-dependent"


def _validity_status(expected: str, validation: ValidationResult | None) -> str:
    if validation is None:
        return "validation-skipped"
    if expected == "valid":
        return "verified-valid" if validation.valid else "validity-mismatch"
    if expected == "invalid":
        return "verified-invalid" if not validation.valid else "validity-mismatch"
    return "verified-valid" if validation.valid else "verified-invalid"


def apply_pipeline(
    data: bytes,
    transformations: Sequence[Transformation],
    *,
    seed: int = 0,
    validate: bool = True,
    max_bytes: int = 50 * 1024 * 1024,
) -> PipelineResult:
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")

    loaded = load_pdf(data, max_bytes=max_bytes)
    document = loaded.to_document()
    state = TransformState()
    notes: list[str] = []

    document_transformations = [
        item for item in transformations if item.document_transform is not None
    ]
    object_order_transformations = [
        item
        for item in document_transformations
        if item.id in {"object-order", "object-order-reverse"}
    ]
    document_transformations = [
        item
        for item in document_transformations
        if item.id not in {"object-order", "object-order-reverse"}
    ] + object_order_transformations

    for transformation in document_transformations:
        document_transform = transformation.document_transform
        if document_transform is None:
            continue
        replacement = document_transform(document, state, seed)
        if replacement is not None:
            document = replacement

    output = document.to_bytes(
        options=state.options,
        object_order=state.object_order,
    )

    for transformation in transformations:
        byte_transform = transformation.byte_transform
        if byte_transform is None:
            continue
        output = byte_transform(output, seed)

    validation = validate_pdf_bytes(output, max_bytes=max_bytes) if validate else None
    expected = expected_validity(transformations)
    status = _validity_status(expected, validation)
    notes.extend(state.notes)

    return PipelineResult(
        data=output,
        transformation_ids=tuple(item.id for item in transformations),
        seed=seed,
        expected_validity=expected,
        validity_status=status,
        semantic_equivalence_expected=all(
            item.manifest.semantic_equivalence_expected for item in transformations
        ),
        input_sha256=sha256_bytes(data),
        output_sha256=sha256_bytes(output),
        validation=validation,
        notes=tuple(notes),
    )
