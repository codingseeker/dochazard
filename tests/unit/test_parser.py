"""Tests for the low-level PDF parser."""

from __future__ import annotations

import pytest

from dochazard.core.objects import (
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
from dochazard.core.parser import Parser, PdfParseError
from dochazard.core.serializer import serialize_object


@pytest.mark.parametrize(
    ("source", "expected"),
    [
        (b"null", PdfNull()),
        (b"true", PdfBool(True)),
        (b"false", PdfBool(False)),
        (b"123", PdfNumber(123)),
        (b"-4.5", PdfNumber(-4.5)),
        (b"/Type", PdfName(b"Type")),
        (b"/A#20B", PdfName(b"A B")),
        (b"(hello)", PdfString(b"hello")),
        (b"(a(b)c)", PdfString(b"a(b)c")),
        (b"(a\\nb\\101)", PdfString(b"a\nbA")),
        (b"<4142>", PdfString.hex(b"AB")),
        (b"<4 1 4 2>", PdfString.hex(b"AB")),
        (b"<414>", PdfString.hex(b"A@")),
        (b"[1 (two) /Three]", PdfArray([PdfNumber(1), PdfString(b"two"), PdfName(b"Three")])),
        (
            b"<< /A 1 /B [true] >>",
            PdfDictionary({b"A": PdfNumber(1), b"B": PdfArray([PdfBool(True)])}),
        ),
        (b"12 0 R", PdfReference(12, 0)),
        (b"12 0", PdfNumber(12)),
    ],
)
def test_parse_objects(source: bytes, expected: object) -> None:
    assert Parser(source).parse_object() == expected


def test_parse_reference_requires_r_token() -> None:
    parser = Parser(b"12 0 X")
    assert parser.parse_object() == PdfNumber(12)
    assert parser.pos == 2

    parser = Parser(b"12 0 R")
    assert parser.parse_object() == PdfReference(12, 0)


def test_parse_comments_and_whitespace() -> None:
    parser = Parser(b"% comment\n  42 % trailing")
    assert parser.parse_object() == PdfNumber(42)


def test_parse_indirect_object() -> None:
    parser = Parser(b"3 1 obj\n<</A 1>>\nendobj\n")
    obj = parser.parse_indirect_object()
    assert obj.object_number == 3
    assert obj.generation == 1
    assert isinstance(obj.value, PdfDictionary)


def test_parse_stream() -> None:
    data = b"1 0 obj\n<</Length 5>>\nstream\nabcde\nendstream\nendobj\n"
    obj = Parser(data).parse_indirect_object()
    assert isinstance(obj.value, PdfStream)
    assert obj.value.data == b"abcde"


def test_parse_stream_with_binary_payload() -> None:
    payload = b"\x00\x01(\nendstream\n"
    data = (
        b"1 0 obj\n<</Length "
        + str(len(payload)).encode()
        + b">>\nstream\n"
        + payload
        + b"\nendstream\nendobj\n"
    )
    obj = Parser(data).parse_indirect_object()
    assert isinstance(obj.value, PdfStream)
    assert obj.value.data == payload


def test_parse_stream_detects_short_length() -> None:
    data = b"1 0 obj\n<</Length 2>>\nstream\nabcde\nendstream\nendobj\n"
    with pytest.raises(PdfParseError):
        Parser(data).parse_indirect_object()


def test_parse_stream_detects_missing_endstream() -> None:
    data = b"1 0 obj\n<</Length 3>>\nstream\nabc\nendobj\n"
    with pytest.raises(PdfParseError):
        Parser(data).parse_indirect_object()


def test_parse_stream_indirect_length() -> None:
    data = b"1 0 obj\n<</Length 2 0 R>>\nstream\nabc\nendstream\nendobj\n"
    with pytest.raises(PdfParseError):
        Parser(data).parse_indirect_object()

    def resolve(reference: PdfReference) -> PdfNumber | None:
        return PdfNumber(3) if reference == PdfReference(2) else None

    obj = Parser(data, resolve=resolve).parse_indirect_object()
    assert isinstance(obj.value, PdfStream)
    assert obj.value.data == b"abc"


def test_parse_rejects_garbage() -> None:
    with pytest.raises(PdfParseError):
        Parser(b"@@@").parse_object()


def test_parse_roundtrip_of_serialized_values() -> None:
    values = [
        PdfName(b"A B#"),
        PdfString(b"(nested)\\)\x00\xff"),
        PdfArray([PdfNumber(1), PdfReference(2, 1), PdfNull()]),
        PdfDictionary({b"Key": PdfString(b"value"), b"Nested": PdfArray([PdfBool(True)])}),
    ]
    for value in values:
        parsed = Parser(serialize_object(value)).parse_object()
        if isinstance(value, PdfString):
            assert isinstance(parsed, PdfString)
            assert parsed.data == value.data
        else:
            assert parsed == value
