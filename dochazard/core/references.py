"""Helpers for walking and checking indirect object references."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfDictionary,
    PdfObject,
    PdfReference,
    PdfStream,
)

__all__ = [
    "InvalidReference",
    "check_references",
    "iter_object_references",
    "iter_references",
]


@dataclass(frozen=True, slots=True)
class InvalidReference:
    """A reference that does not resolve to a matching indirect object."""

    source: str
    reference: PdfReference


def iter_references(obj: PdfObject) -> Iterator[PdfReference]:
    """Yield every reference contained in an object graph."""

    if isinstance(obj, PdfReference):
        yield obj
    elif isinstance(obj, PdfArray):
        for item in obj.items:
            yield from iter_references(item)
    elif isinstance(obj, PdfDictionary):
        for value in obj.entries.values():
            yield from iter_references(value)
    elif isinstance(obj, PdfStream):
        yield from iter_references(obj.dictionary)


def iter_object_references(
    objects: Mapping[int, IndirectObject],
) -> Iterator[tuple[str, PdfReference]]:
    """Yield ``(source, reference)`` pairs for all indirect objects."""

    for number in sorted(objects):
        obj = objects[number]
        for reference in iter_references(obj.value):
            yield f"{number} {obj.generation} obj", reference


def check_references(
    objects: Mapping[int, IndirectObject],
    extra: Iterable[tuple[str, PdfReference]] = (),
) -> list[InvalidReference]:
    """Return all references that do not resolve to an existing object."""

    invalid: list[InvalidReference] = []
    for source, reference in [*iter_object_references(objects), *extra]:
        target = objects.get(reference.object_number)
        if target is None or target.generation != reference.generation:
            invalid.append(InvalidReference(source=source, reference=reference))
    return invalid
