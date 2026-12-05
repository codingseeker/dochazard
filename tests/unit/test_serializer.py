"""Tests for PDF serialization."""

from __future__ import annotations

import math

import pytest

from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfBool,
    PdfDictionary,
    PdfName,
    PdfNull,
    PdfNumber,
    PdfReference,
    PdfStream,
    PdfString,
)
from dochazard.core.parser import Parser
from dochazard.core.serializer import (
    encode_hex_string,
    encode_literal_string,
    encode_name,
    serialize_indirect_object,
    serialize_object,
)


def test_serialize_nulls_and_booleans() -> None:
    assert serialize_object(PdfNull()) == b"null"
    assert serialize_object(PdfBool(True)) == b"true"
    assert serialize_object(PdfBool(False)) == b"false"


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, b"0"),
        (-12, b"-12"),
        (1.5, b"1.5"),
        (1.0, b"1"),
        (1e20, b"100000000000000000000"),
        (1e-7, b"0.0000001"),
        (-0.0, b"0"),
    ],
)
def test_serialize_numbers(value: int | float, expected: bytes) -> None:
    assert serialize_object(PdfNumber(value)) == expected


def test_serialize_rejects_non_finite_numbers() -> None:
    for value in (math.inf, -math.inf, math.nan):
        with pytest.raises(ValueError):
            serialize_object(PdfNumber(value))


def test_literal_string_escaping() -> None:
    encoded = encode_literal_string(b"a(b)\\c\n\x00\xff")
    assert encoded == b"(a\\(b\\)\\\\c\\n\\000\\377)"


def test_hex_string_encoding() -> None:
    assert encode_hex_string(b"\x00\xab\xff") == b"<00ABFF>"


def test_name_encoding() -> None:
    assert encode_name(b"Type") == b"Type"
    assert encode_name(b"A B#/") == b"A#20B#23#2F"
    assert encode_name(b"\x00\xff") == b"#00#FF"


def test_names_strings_arrays_and_dictionaries() -> None:
    value = PdfDictionary(
        {
            b"Type": PdfName(b"Example"),
            b"Key": PdfString(b"value"),
            b"Hex": PdfString.hex(b"\x01\x02"),
            b"Array": PdfArray([PdfNumber(1), PdfNumber(2)]),
        }
    )
    assert serialize_object(value) == b"<</Type /Example /Key (value) /Hex <0102> /Array [1 2]>>"


def test_reference_serialization() -> None:
    assert serialize_object(PdfReference(12, 3)) == b"12 3 R"


def test_stream_serialization_uses_actual_length() -> None:
    stream = PdfStream(PdfDictionary({b"Type": PdfName(b"X")}), b"abc\ndef")
    encoded = serialize_object(stream)
    assert encoded == b"<</Type /X /Length 7>>\nstream\nabc\ndef\nendstream"
    parsed = Parser(b"1 0 obj\n" + encoded + b"\nendobj\n").parse_indirect_object()
    assert isinstance(parsed.value, PdfStream)
    assert parsed.value.data == b"abc\ndef"
    assert parsed.value.dictionary.get("Length") == PdfNumber(7)


def test_indirect_object_serialization() -> None:
    obj = IndirectObject(4, 1, PdfDictionary({b"A": PdfNumber(1)}))
    assert serialize_indirect_object(obj) == b"4 1 obj\n<</A 1>>\nendobj\n"
