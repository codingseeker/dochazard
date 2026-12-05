from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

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
    "SerializationOptions",
    "encode_hex_string",
    "encode_literal_string",
    "encode_name",
    "serialize_indirect_object",
    "serialize_object",
]

NameEncoding = Literal["canonical", "hex"]
StringEncoding = Literal["auto", "literal", "hex"]
DictionaryOrder = Literal["preserve", "sorted", "reverse"]
Spacing = Literal["compact", "pretty"]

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


@dataclass(frozen=True, slots=True)
class SerializationOptions:
    name_encoding: NameEncoding = "canonical"
    string_encoding: StringEncoding = "auto"
    dictionary_order: DictionaryOrder = "preserve"
    spacing: Spacing = "compact"

    def __post_init__(self) -> None:
        if self.name_encoding not in {"canonical", "hex"}:
            raise ValueError("invalid name_encoding")
        if self.string_encoding not in {"auto", "literal", "hex"}:
            raise ValueError("invalid string_encoding")
        if self.dictionary_order not in {"preserve", "sorted", "reverse"}:
            raise ValueError("invalid dictionary_order")
        if self.spacing not in {"compact", "pretty"}:
            raise ValueError("invalid spacing")


_DEFAULT_OPTIONS = SerializationOptions()


def encode_name(value: bytes) -> bytes:
    encoded = bytearray()
    for byte in value:
        if byte in _NAME_SAFE:
            encoded.append(byte)
        else:
            encoded.extend(b"#")
            encoded.extend(f"{byte:02X}".encode("ascii"))
    return bytes(encoded)


def _encode_name_hex(value: bytes) -> bytes:
    encoded = bytearray()
    for byte in value:
        encoded.extend(b"#")
        encoded.extend(f"{byte:02X}".encode("ascii"))
    return bytes(encoded)


def encode_literal_string(data: bytes) -> bytes:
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
    return b"<" + data.hex().upper().encode("ascii") + b">"


def _format_number(value: int | float) -> bytes:
    if isinstance(value, int):
        return str(value).encode("ascii")

    if not math.isfinite(value):
        raise ValueError("PDF numbers must be finite")

    decimal = Decimal(repr(value))
    text = format(decimal, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in {"", "-0"}:
        text = "0"
    return text.encode("ascii")


def _dictionary_keys(obj: PdfDictionary, options: SerializationOptions) -> list[bytes]:
    keys = list(obj.entries)
    if options.dictionary_order == "sorted":
        keys.sort()
    elif options.dictionary_order == "reverse":
        keys.reverse()
    return keys


def _serialize_name(value: bytes, options: SerializationOptions) -> bytes:
    if options.name_encoding == "hex":
        return b"/" + _encode_name_hex(value)
    return b"/" + encode_name(value)


def _serialize_string(obj: PdfString, options: SerializationOptions) -> bytes:
    if options.string_encoding == "hex":
        return encode_hex_string(obj.data)
    if options.string_encoding == "literal":
        return encode_literal_string(obj.data)
    if obj.hexadecimal:
        return encode_hex_string(obj.data)
    return encode_literal_string(obj.data)


def serialize_object(
    obj: PdfObject,
    options: SerializationOptions | None = None,
) -> bytes:
    if options is None:
        options = _DEFAULT_OPTIONS

    if isinstance(obj, PdfNull):
        return b"null"
    if isinstance(obj, PdfBool):
        return b"true" if obj.value else b"false"
    if isinstance(obj, PdfNumber):
        return _format_number(obj.value)
    if isinstance(obj, PdfString):
        return _serialize_string(obj, options)
    if isinstance(obj, PdfName):
        return _serialize_name(obj.value, options)
    if isinstance(obj, PdfReference):
        return f"{obj.object_number} {obj.generation} R".encode("ascii")
    if isinstance(obj, PdfArray):
        if not obj.items:
            return b"[]"
        if options.spacing == "pretty":
            body = b"\n".join(b"  " + serialize_object(item, options) for item in obj.items)
            return b"[\n" + body + b"\n]"
        return b"[" + b" ".join(serialize_object(item, options) for item in obj.items) + b"]"
    if isinstance(obj, PdfDictionary):
        if not obj.entries:
            return b"<<>>"
        if options.spacing == "pretty":
            body = b"\n".join(
                b"  "
                + _serialize_name(key, options)
                + b" "
                + serialize_object(obj.entries[key], options)
                for key in _dictionary_keys(obj, options)
            )
            return b"<<\n" + body + b"\n>>"
        body = b" ".join(
            _serialize_name(key, options) + b" " + serialize_object(obj.entries[key], options)
            for key in _dictionary_keys(obj, options)
        )
        return b"<<" + body + b">>"
    if isinstance(obj, PdfStream):
        dictionary = obj.dictionary.copy()
        dictionary[b"Length"] = PdfNumber(len(obj.data))
        return serialize_object(dictionary, options) + b"\nstream\n" + obj.data + b"\nendstream"

    raise TypeError(f"cannot serialize {type(obj).__name__}")


def serialize_indirect_object(
    obj: IndirectObject,
    options: SerializationOptions | None = None,
) -> bytes:
    header = f"{obj.object_number} {obj.generation} obj\n".encode("ascii")
    return header + serialize_object(obj.value, options) + b"\nendobj\n"
