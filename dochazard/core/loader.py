from __future__ import annotations

import re
from dataclasses import dataclass

from dochazard.core.document import PdfDocument
from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfDictionary,
    PdfObject,
    PdfReference,
    PdfString,
)
from dochazard.core.parser import Parser, PdfParseError
from dochazard.core.xref import XrefTable, find_startxref, parse_xref

__all__ = ["LoadedPdf", "PdfLoadError", "load_pdf"]

_HEADER_RE = re.compile(rb"%PDF-(\d+\.\d+)")
_RESERVED_TRAILER_KEYS = {b"Size", b"Root", b"Info", b"ID", b"Encrypt", b"Prev", b"XRefStm"}


class PdfLoadError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class LoadedPdf:
    version: str
    root: PdfReference
    info: PdfReference | None
    file_id: bytes | None
    trailer_extra: dict[bytes, PdfObject]
    objects: dict[int, IndirectObject]
    trailer: PdfDictionary

    def to_document(self) -> PdfDocument:
        document = PdfDocument(
            version=self.version,
            root=self.root,
            info=self.info,
            file_id=self.file_id,
            trailer_extra=self.trailer_extra,
        )
        for number in sorted(self.objects):
            obj = self.objects[number]
            document.add_object(obj.value, number=number, generation=obj.generation)
        return document


class _Resolver:
    def __init__(self, data: bytes, xref: XrefTable) -> None:
        self.data = data
        self.xref = xref
        self.cache: dict[int, IndirectObject | None] = {}
        self.active: set[int] = set()

    def resolve(self, reference: PdfReference) -> PdfObject | None:
        obj = self.get(reference.object_number)
        if obj is None or obj.generation != reference.generation:
            return None
        return obj.value

    def get(self, number: int) -> IndirectObject | None:
        if number in self.cache:
            return self.cache[number]
        entry = self.xref.entries.get(number)
        if entry is None or not entry.in_use:
            self.cache[number] = None
            return None
        if number in self.active:
            raise PdfParseError("cyclic reference while resolving stream length", entry.offset)
        self.active.add(number)
        try:
            parser = Parser(self.data, entry.offset, self.resolve)
            obj = parser.parse_indirect_object()
        finally:
            self.active.discard(number)
        if obj.object_number != number:
            raise PdfParseError(
                f"xref entry {number} points to object {obj.object_number}", entry.offset
            )
        if obj.generation != entry.generation:
            raise PdfParseError(
                f"xref generation {entry.generation} does not match object generation "
                f"{obj.generation}",
                entry.offset,
            )
        self.cache[number] = obj
        return obj


def _read_file_id(trailer: PdfDictionary) -> bytes | None:
    value = trailer.get("ID")
    if value is None:
        return None
    if (
        not isinstance(value, PdfArray)
        or len(value) != 2
        or not all(isinstance(item, PdfString) for item in value.items)
    ):
        raise PdfLoadError("trailer /ID must be an array of two strings")
    first = value.items[0]
    assert isinstance(first, PdfString)
    return first.data


def load_pdf(data: bytes, *, max_bytes: int | None = None) -> LoadedPdf:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    payload = bytes(data)
    if max_bytes is not None and len(payload) > max_bytes:
        raise PdfLoadError(f"document is {len(payload)} bytes; limit is {max_bytes}")

    header = _HEADER_RE.match(payload)
    if header is None:
        raise PdfLoadError("file does not start with a PDF header")
    version = header.group(1).decode("ascii")

    try:
        start_offset = find_startxref(payload)
        xref = parse_xref(payload, start_offset)
    except PdfParseError as exc:
        raise PdfLoadError(str(exc)) from exc

    if xref.trailer.get("Encrypt") is not None:
        raise PdfLoadError("encrypted PDFs are not supported by this version")
    if xref.trailer.get("Prev") is not None:
        raise PdfLoadError("incremental updates are not supported by this version")
    if xref.trailer.get("XRefStm") is not None:
        raise PdfLoadError("cross-reference streams are not supported by this version")

    root_value = xref.trailer.get("Root")
    if not isinstance(root_value, PdfReference):
        raise PdfLoadError("trailer /Root must be an indirect reference")
    info_value = xref.trailer.get("Info")
    if info_value is not None and not isinstance(info_value, PdfReference):
        raise PdfLoadError("trailer /Info must be an indirect reference")

    trailer_extra: dict[bytes, PdfObject] = {}
    for key, value in xref.trailer.items():
        if key in _RESERVED_TRAILER_KEYS:
            continue
        trailer_extra[key] = value

    resolver = _Resolver(payload, xref)
    objects: dict[int, IndirectObject] = {}
    for number, entry in sorted(xref.entries.items()):
        if not entry.in_use:
            continue
        if entry.offset >= len(payload):
            raise PdfLoadError(f"xref entry {number} points outside the file")
        try:
            obj = resolver.get(number)
        except (PdfParseError, ValueError, TypeError) as exc:
            raise PdfLoadError(f"cannot parse object {number}: {exc}") from exc
        if obj is None:
            raise PdfLoadError(f"cannot resolve object {number}")
        objects[number] = obj

    return LoadedPdf(
        version=version,
        root=root_value,
        info=info_value,
        file_id=_read_file_id(xref.trailer),
        trailer_extra=trailer_extra,
        objects=objects,
        trailer=xref.trailer,
    )
