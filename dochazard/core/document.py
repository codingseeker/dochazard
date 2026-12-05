"""PDF document construction and classic serialization."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from dochazard.core.objects import (
    IndirectObject,
    PdfDictionary,
    PdfObject,
    PdfReference,
    PdfStream,
    to_pdf,
)
from dochazard.core.references import InvalidReference, check_references
from dochazard.core.serializer import serialize_indirect_object, serialize_object
from dochazard.core.trailer import build_trailer
from dochazard.core.xref import build_xref_table

__all__ = ["PdfDocument", "PdfDocumentError"]

_VERSION_RE = re.compile(r"^\d+\.\d+$")
_BINARY_COMMENT = b"%\xe2\xe3\xcf\xd3\n"


class PdfDocumentError(ValueError):
    """Raised when a document cannot be assembled safely."""


class PdfDocument:
    """A collection of indirect objects plus trailer information.

    The class does not hold a mutable byte buffer.  ``to_bytes`` performs the
    complete two-pass serialization required to calculate cross-reference
    offsets.
    """

    def __init__(
        self,
        *,
        version: str = "1.7",
        root: PdfReference | None = None,
        info: PdfReference | None = None,
        file_id: bytes | None = None,
        trailer_extra: Mapping[str | bytes, PdfObject] | None = None,
    ) -> None:
        if not _VERSION_RE.match(version):
            raise PdfDocumentError(f"invalid PDF version: {version!r}")
        if file_id is not None and not file_id:
            raise PdfDocumentError("file_id must be non-empty")

        self.version = version
        self.root = root
        self.info = info
        self.file_id = file_id
        self.trailer_extra: dict[bytes, PdfObject] = {}
        reserved = {b"Size", b"Root", b"Info", b"ID"}
        for key, value in (trailer_extra or {}).items():
            encoded_key = key.encode("utf-8") if isinstance(key, str) else key
            if not isinstance(encoded_key, bytes):
                raise PdfDocumentError("trailer keys must be str or bytes")
            if encoded_key in reserved:
                raise PdfDocumentError(f"trailer key {encoded_key!r} is managed internally")
            self.trailer_extra[encoded_key] = to_pdf(value)
        self._objects: dict[int, IndirectObject] = {}
        self._next_object_number = 1

    @property
    def objects(self) -> Mapping[int, IndirectObject]:
        return self._objects

    def __len__(self) -> int:
        return len(self._objects)

    def add_object(
        self,
        value: PdfObject | Any,
        *,
        number: int | None = None,
        generation: int = 0,
    ) -> PdfReference:
        """Add an indirect object and return its reference."""

        pdf_value = to_pdf(value)
        if number is None:
            number = self._next_object_number
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise PdfDocumentError("object number must be a positive integer")
        if number in self._objects:
            raise PdfDocumentError(f"object {number} already exists")

        obj = IndirectObject(number, generation, pdf_value)
        self._objects[number] = obj
        self._next_object_number = max(self._next_object_number, number + 1)
        return obj.reference

    def add_stream(
        self,
        data: bytes,
        *,
        dictionary: PdfDictionary | Mapping[str | bytes, Any] | None = None,
        number: int | None = None,
    ) -> PdfReference:
        if isinstance(dictionary, PdfDictionary):
            stream_dict = dictionary
        else:
            stream_dict = PdfDictionary()
            for key, value in (dictionary or {}).items():
                stream_dict[key] = value
        return self.add_object(PdfStream(stream_dict, data), number=number)

    def object(self, reference: PdfReference) -> IndirectObject:
        obj = self._objects.get(reference.object_number)
        if obj is None or obj.generation != reference.generation:
            raise PdfDocumentError(
                f"unknown object reference {reference.object_number} {reference.generation} R"
            )
        return obj

    def set_root(self, reference: PdfReference) -> None:
        self.object(reference)
        self.root = reference

    def set_info(self, reference: PdfReference) -> None:
        self.object(reference)
        self.info = reference

    def invalid_references(self) -> list[InvalidReference]:
        """Return references that do not resolve to a matching object."""

        extra: list[tuple[str, PdfReference]] = []
        if self.root is not None:
            extra.append(("document /Root", self.root))
        if self.info is not None:
            extra.append(("document /Info", self.info))
        return check_references(self._objects, extra)

    def _body(self) -> tuple[bytes, bytes, dict[int, int]]:
        header = f"%PDF-{self.version}\n".encode("ascii") + _BINARY_COMMENT
        body = bytearray()
        offsets: dict[int, int] = {}

        for number in sorted(self._objects):
            offsets[number] = len(header) + len(body)
            body.extend(serialize_indirect_object(self._objects[number]))

        return header, bytes(body), offsets

    def _derive_file_id(self) -> bytes:
        if self.file_id is not None:
            return self.file_id
        header, body, _ = self._body()
        return hashlib.sha256(header + body).digest()[:16]

    def to_bytes(self) -> bytes:
        if self.root is None:
            raise PdfDocumentError("cannot serialize a document without a /Root reference")
        self.object(self.root)
        if self.info is not None:
            self.object(self.info)

        header, body, offsets = self._body()
        size = max(self._objects, default=0) + 1
        generations = {number: obj.generation for number, obj in self._objects.items()}
        xref = build_xref_table(offsets, size=size, generations=generations)
        trailer = build_trailer(
            size=size,
            root=self.root,
            info=self.info,
            file_id=self._derive_file_id(),
            extra=self.trailer_extra,
        )

        startxref = len(header) + len(body)
        return (
            header
            + body
            + xref
            + b"trailer\n"
            + serialize_object(trailer)
            + b"\nstartxref\n"
            + str(startxref).encode("ascii")
            + b"\n%%EOF\n"
        )

    def write(
        self,
        path: str | Path,
        *,
        force: bool = False,
        max_bytes: int | None = None,
    ) -> Path:
        from dochazard.utils.filesystem import write_bytes

        data = self.to_bytes()
        return write_bytes(path, data, force=force, max_bytes=max_bytes)
