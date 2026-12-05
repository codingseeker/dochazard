"""Serialization of PDF objects to bytes.

All serialization is deterministic: given the same object graph, the same
bytes are produced.  Serialization does not perform compression or any other
transformation.
"""

from __future__ import annotations

import math
from decimal import Decimal

from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfBool,
    PdfDictionary,
    PdfName,
    PdfNull,
    PdfNumber,
    PdfObject,
    PdfReference,
    PdfStream,
    PdfString,
)

__all__ = [
    "encode_hex_string",
    "encode_literal_string",
    "encode_name",
    "serialize_indirect_object",
    "serialize_object",
]

_WHITESPACE = frozenset(b"\x00\t\n\x0c\r ")
_DELIMITERS = frozenset(b"()<>[]{}/%")
_NAME_SAFE = frozenset(
    byte for byte in range(0x21, 0x7F) if byte not in _DELIMITERS and byte != ord("#")
)

_STRING_ESCAPES = {
    0x0A: b"\\n",
    0x0D: b"\\r",
    0x09: b"\\t",
    0x08: b"\\b",
    0x0C: b"\\f",
    0x28: b"\\(",
    0x29: b"\\)",
    0x5C: b"\\\\",
}


def encode_name(value: bytes) -> bytes:
    """Encode a PDF name body (without the leading slash).

    Bytes that are whitespace, delimiters, ``#`` or non-ASCII are written as
    ``#XX``.  This is the canonical representation used by DocHazard.
    """

    encoded = bytearray()
    for byte in value:
        if byte in _NAME_SAFE:
            encoded.append(byte)
        else:
            encoded.extend(b"#")
            encoded.extend(f"{byte:02X}".encode("ascii"))
    return bytes(encoded)


def encode_literal_string(data: bytes) -> bytes:
    """Encode bytes as a PDF literal string, including the parentheses."""

    encoded = bytearray(b"(")
    for byte in data:
        escape = _STRING_ESCAPES.get(byte)
        if escape is not None:
            encoded.extend(escape)
        elif 0x20 <= byte <= 0x7E:
            encoded.append(byte)
        else:
            encoded.extend(f"\\{byte:03o}".encode("ascii"))
    encoded.extend(b")")
    return bytes(encoded)


def encode_hex_string(data: bytes) -> bytes:
    """Encode bytes as a PDF hexadecimal string."""

    return b"<" + data.hex().upper().encode("ascii") + b">"


def _format_number(value: int | float) -> bytes:
    if isinstance(value, int):
        return str(value).encode("ascii")

    if not math.isfinite(value):
        raise ValueError("PDF numbers must be finite")

    # ``repr`` already gives the shortest round-trippable representation on
    # current CPython, but may use exponent notation.  Decimal expands it into
    # ordinary fixed-point notation, which PDF requires.
    decimal = Decimal(repr(value))
    text = format(decimal, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        text = "0"
    return text.encode("ascii")


def serialize_object(obj: PdfObject) -> bytes:
    """Serialize one PDF object (without an indirect object wrapper)."""

    if isinstance(obj, PdfNull):
        return b"null"
    if isinstance(obj, PdfBool):
        return b"true" if obj.value else b"false"
    if isinstance(obj, PdfNumber):
        return _format_number(obj.value)
    if isinstance(obj, PdfString):
        if obj.hexadecimal:
            return encode_hex_string(obj.data)
        return encode_literal_string(obj.data)
    if isinstance(obj, PdfName):
        return b"/" + encode_name(obj.value)
    if isinstance(obj, PdfReference):
        return f"{obj.object_number} {obj.generation} R".encode("ascii")
    if isinstance(obj, PdfArray):
        return b"[" + b" ".join(serialize_object(item) for item in obj.items) + b"]"
    if isinstance(obj, PdfDictionary):
        if not obj.entries:
            return b"<<>>"
        body = b" ".join(
            b"/" + encode_name(key) + b" " + serialize_object(value)
            for key, value in obj.entries.items()
        )
        return b"<<" + body + b">>"
    if isinstance(obj, PdfStream):
        dictionary = obj.dictionary.copy()
        dictionary[b"Length"] = PdfNumber(len(obj.data))
        return serialize_object(dictionary) + b"\nstream\n" + obj.data + b"\nendstream"

    raise TypeError(f"cannot serialize {type(obj).__name__}")


def serialize_indirect_object(obj: IndirectObject) -> bytes:
    """Serialize an indirect object, including its wrapper and trailing newline."""

    header = f"{obj.object_number} {obj.generation} obj\n".encode("ascii")
    return header + serialize_object(obj.value) + b"\nendobj\n"
