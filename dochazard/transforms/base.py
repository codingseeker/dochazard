from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from dochazard.core.document import PdfDocument
from dochazard.core.serializer import (
    DictionaryOrder,
    NameEncoding,
    SerializationOptions,
    Spacing,
    StringEncoding,
)

__all__ = [
    "ByteTransform",
    "DocumentTransform",
    "TransformState",
    "Transformation",
    "TransformationManifest",
]

_TRANSFORMATION_ID_RE = re.compile(r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")
ValidityExpectation = Literal["valid", "invalid", "input-dependent"]
TransformPhase = Literal["document", "bytes"]


@dataclass(frozen=True, slots=True)
class TransformationManifest:
    id: str
    name: str
    description: str
    level: int
    phase: TransformPhase
    input_requirements: str
    output_guarantees: str
    semantic_equivalence_expected: bool
    validity_expected: ValidityExpectation
    reversible: bool
    validation_requirements: str
    deterministic: bool = True
    tags: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not _TRANSFORMATION_ID_RE.fullmatch(self.id):
            raise ValueError(f"invalid transformation id: {self.id!r}")
        if not 0 <= self.level <= 4:
            raise ValueError("transformation level must be between 0 and 4")
        if self.phase not in {"document", "bytes"}:
            raise ValueError("transformation phase must be 'document' or 'bytes'")
        if self.validity_expected not in {"valid", "invalid", "input-dependent"}:
            raise ValueError("invalid validity expectation")
        for field_name in (
            "name",
            "description",
            "input_requirements",
            "output_guarantees",
            "validation_requirements",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "level": self.level,
            "phase": self.phase,
            "input_requirements": self.input_requirements,
            "output_guarantees": self.output_guarantees,
            "semantic_equivalence_expected": self.semantic_equivalence_expected,
            "validity_expected": self.validity_expected,
            "reversible": self.reversible,
            "validation_requirements": self.validation_requirements,
            "deterministic": self.deterministic,
            "tags": list(self.tags),
        }


@dataclass(slots=True)
class TransformState:
    options: SerializationOptions = field(default_factory=SerializationOptions)
    object_order: list[int] | None = None
    notes: list[str] = field(default_factory=list)

    def set_options(
        self,
        *,
        name_encoding: NameEncoding | None = None,
        string_encoding: StringEncoding | None = None,
        dictionary_order: DictionaryOrder | None = None,
        spacing: Spacing | None = None,
    ) -> None:
        self.options = SerializationOptions(
            name_encoding=(
                name_encoding if name_encoding is not None else self.options.name_encoding
            ),
            string_encoding=(
                string_encoding if string_encoding is not None else self.options.string_encoding
            ),
            dictionary_order=(
                dictionary_order if dictionary_order is not None else self.options.dictionary_order
            ),
            spacing=spacing if spacing is not None else self.options.spacing,
        )


DocumentTransform = Callable[[PdfDocument, TransformState, int], PdfDocument | None]
ByteTransform = Callable[[bytes, int], bytes]


@dataclass(frozen=True, slots=True)
class Transformation:
    manifest: TransformationManifest
    document_transform: DocumentTransform | None = None
    byte_transform: ByteTransform | None = None

    def __post_init__(self) -> None:
        if self.manifest.phase == "document" and self.document_transform is None:
            raise TypeError("document transformations need a document_transform")
        if self.manifest.phase == "bytes" and self.byte_transform is None:
            raise TypeError("byte transformations need a byte_transform")
        if self.document_transform is not None and self.byte_transform is not None:
            raise TypeError("a transformation cannot have both transform phases")

    @property
    def id(self) -> str:
        return self.manifest.id

    def to_dict(self) -> dict[str, object]:
        return self.manifest.to_dict()
