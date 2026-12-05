"""Property-based tests for serialization and determinism."""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from dochazard.core.objects import IndirectObject, PdfName, PdfNumber, PdfStream, PdfString
from dochazard.core.parser import Parser
from dochazard.core.serializer import serialize_indirect_object, serialize_object
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf

pytestmark = pytest.mark.property


@given(st.binary(max_size=100))
@settings(max_examples=100)
def test_literal_string_roundtrip(data: bytes) -> None:
    encoded = serialize_object(PdfString(data))
    parsed = Parser(encoded).parse_object()
    assert isinstance(parsed, PdfString)
    assert parsed.data == data


@given(st.binary(max_size=50))
@settings(max_examples=100)
def test_name_roundtrip(data: bytes) -> None:
    encoded = serialize_object(PdfName(data))
    parsed = Parser(encoded).parse_object()
    assert isinstance(parsed, PdfName)
    assert parsed.value == data


@given(st.integers(min_value=-(10**30), max_value=10**30))
@settings(max_examples=100)
def test_integer_roundtrip(value: int) -> None:
    encoded = serialize_object(PdfNumber(value))
    parsed = Parser(encoded).parse_object()
    assert isinstance(parsed, PdfNumber)
    assert parsed.value == value


@given(st.binary(max_size=200))
@settings(max_examples=100)
def test_stream_roundtrip(data: bytes) -> None:
    obj = IndirectObject(1, 0, PdfStream.of(data, Type="Test"))
    parsed = Parser(serialize_indirect_object(obj)).parse_indirect_object()
    assert isinstance(parsed.value, PdfStream)
    assert parsed.value.data == data
    assert parsed.value.dictionary.get("Length") == PdfNumber(len(data))


@given(
    st.integers(min_value=0, max_value=10**6),
    st.text(max_size=40),
    st.text(max_size=200),
)
@settings(max_examples=40)
def test_generation_is_deterministic(seed: int, title: str, text: str) -> None:
    spec = DocumentSpec(seed=seed, title=title, text=text)
    assert generate_minimal_pdf(spec) == generate_minimal_pdf(spec)
