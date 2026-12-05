"""Trailer construction and helpers."""

from __future__ import annotations

from dochazard.core.objects import (
    PdfArray,
    PdfDictionary,
    PdfNumber,
    PdfObject,
    PdfReference,
    PdfString,
)

__all__ = ["MAX_XREF_OFFSET", "build_trailer"]

MAX_XREF_OFFSET = 9_999_999_999


def build_trailer(
    *,
    size: int,
    root: PdfReference,
    info: PdfReference | None = None,
    file_id: bytes | None = None,
    extra: dict[bytes, PdfObject] | None = None,
) -> PdfDictionary:
    """Build a classic trailer dictionary in deterministic key order."""

    if size < 1:
        raise ValueError("trailer /Size must be >= 1")

    entries: dict[bytes, PdfObject] = {
        b"Size": PdfNumber(size),
        b"Root": root,
    }
    if info is not None:
        entries[b"Info"] = info
    if file_id is not None:
        if not isinstance(file_id, (bytes, bytearray)) or len(file_id) == 0:
            raise ValueError("file_id must be non-empty bytes")
        identifier = PdfString.hex(bytes(file_id))
        entries[b"ID"] = PdfArray([identifier, identifier])
    if extra:
        for key, value in extra.items():
            entries[key] = value
    return PdfDictionary(entries)
