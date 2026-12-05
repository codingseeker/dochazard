from __future__ import annotations

import random
from collections.abc import Mapping

from dochazard.core.document import PdfDocument
from dochazard.core.objects import (
    PdfArray,
    PdfDictionary,
    PdfObject,
    PdfReference,
    PdfStream,
)
from dochazard.transforms.base import Transformation, TransformationManifest, TransformState

__all__ = ["MODULES"]


def _identity(
    document: PdfDocument,
    state: TransformState,
    seed: int,
) -> PdfDocument:
    del state, seed
    return document


def _dictionary_order(document: PdfDocument, state: TransformState, seed: int) -> None:
    del document, seed
    state.set_options(dictionary_order="sorted")


def _dictionary_order_reverse(document: PdfDocument, state: TransformState, seed: int) -> None:
    del document, seed
    state.set_options(dictionary_order="reverse")


def _shuffled_order(document: PdfDocument, state: TransformState, seed: int) -> None:
    order = sorted(document.objects)
    random.Random(seed).shuffle(order)
    state.object_order = order


def _reversed_order(document: PdfDocument, state: TransformState, seed: int) -> None:
    del seed
    state.object_order = sorted(document.objects, reverse=True)


def _remap_object(value: PdfObject, mapping: Mapping[int, int]) -> PdfObject:
    if isinstance(value, PdfReference):
        return PdfReference(mapping[value.object_number], value.generation)
    if isinstance(value, PdfArray):
        return PdfArray([_remap_object(item, mapping) for item in value.items])
    if isinstance(value, PdfDictionary):
        return PdfDictionary(
            {key: _remap_object(item, mapping) for key, item in value.entries.items()}
        )
    if isinstance(value, PdfStream):
        remapped = _remap_object(value.dictionary, mapping)
        if not isinstance(remapped, PdfDictionary):
            raise TypeError("stream dictionary did not remain a dictionary")
        return PdfStream(remapped, value.data)
    return value


def _remap_reference(
    reference: PdfReference | None,
    mapping: Mapping[int, int],
) -> PdfReference | None:
    if reference is None:
        return None
    return PdfReference(mapping[reference.object_number], reference.generation)


def _renumber(document: PdfDocument, state: TransformState, seed: int) -> PdfDocument:
    old_numbers = sorted(document.objects)
    new_numbers = list(range(1, len(old_numbers) + 1))
    random.Random(seed + 1).shuffle(new_numbers)
    mapping = dict(zip(old_numbers, new_numbers, strict=True))

    trailer_extra = {
        key: _remap_object(value, mapping) for key, value in document.trailer_extra.items()
    }
    renumbered = PdfDocument(
        version=document.version,
        root=_remap_reference(document.root, mapping),
        info=_remap_reference(document.info, mapping),
        file_id=document.file_id,
        trailer_extra=trailer_extra,
    )
    for old_number in old_numbers:
        obj = document.objects[old_number]
        renumbered.add_object(
            _remap_object(obj.value, mapping),
            number=mapping[old_number],
            generation=obj.generation,
        )
    state.object_order = None
    return renumbered


MODULES = (
    Transformation(
        manifest=TransformationManifest(
            id="identity",
            name="Identity",
            description="Serializes the loaded document without changing it.",
            level=0,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="The object graph is preserved.",
            semantic_equivalence_expected=True,
            validity_expected="input-dependent",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("identity",),
        ),
        document_transform=_identity,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="dictionary-order",
            name="Sorted dictionary keys",
            description="Serializes dictionary entries in ascending key order.",
            level=2,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="Dictionary semantics are unchanged.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("structure", "dictionaries"),
        ),
        document_transform=_dictionary_order,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="dictionary-order-reverse",
            name="Reversed dictionary keys",
            description="Serializes dictionary entries in descending key order.",
            level=2,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="Dictionary semantics are unchanged.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("structure", "dictionaries"),
        ),
        document_transform=_dictionary_order_reverse,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="object-order",
            name="Deterministic object order",
            description="Writes indirect objects in a seeded shuffled order.",
            level=2,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="All object numbers and xref offsets remain correct.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("structure", "ordering", "randomization"),
        ),
        document_transform=_shuffled_order,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="object-order-reverse",
            name="Reversed object order",
            description="Writes indirect objects in descending object-number order.",
            level=2,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="All object numbers and xref offsets remain correct.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("structure", "ordering"),
        ),
        document_transform=_reversed_order,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="renumber-objects",
            name="Renumbered objects",
            description="Assigns object numbers in a seeded permutation and rewrites references.",
            level=2,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="Every reference, the catalog and the trailer are remapped.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation and reference resolution.",
            tags=("structure", "references", "randomization"),
        ),
        document_transform=_renumber,
    ),
)
