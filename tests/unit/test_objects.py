"""Tests for the PDF object model."""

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
    to_pdf,
)


def test_to_pdf_converts_python_values() -> None:
    assert isinstance(to_pdf(None), PdfNull)
    assert isinstance(to_pdf(True), PdfBool)
    assert isinstance(to_pdf(3), PdfNumber)
    assert isinstance(to_pdf(3.5), PdfNumber)
    assert isinstance(to_pdf("hello"), PdfString)
    assert isinstance(to_pdf(b"hello"), PdfString)
    assert isinstance(to_pdf([1, "two"]), PdfArray)
    converted = to_pdf({"Type": PdfName(b"Catalog")})
    assert isinstance(converted, PdfDictionary)
    assert b"Type" in converted


def test_to_pdf_rejects_unknown_types() -> None:
    with pytest.raises(TypeError):
        to_pdf(object())


def test_pdf_bool_rejects_non_bool() -> None:
    with pytest.raises(TypeError):
        PdfBool(1)  # type: ignore[arg-type]


def test_pdf_number_rejects_bool() -> None:
    with pytest.raises(TypeError):
        PdfNumber(True)


@pytest.mark.parametrize(
    ("number", "generation"),
    [(0, 0), (-1, 0), (1, -1), (1, 65536)],
)
def test_pdf_reference_rejects_invalid_values(number: int, generation: int) -> None:
    with pytest.raises((TypeError, ValueError)):
        PdfReference(number, generation)


def test_dictionary_normalises_keys_and_values() -> None:
    dictionary = PdfDictionary({"Type": "Catalog", b"Count": 1})
    assert dictionary[b"Type"] == PdfString(b"Catalog")
    assert dictionary.get("Count") == PdfNumber(1)
    assert "missing" not in dictionary


def test_dictionary_preserves_insertion_order() -> None:
    dictionary = PdfDictionary({"B": 1, "A": 2, "C": 3})
    assert list(dictionary) == [b"B", b"A", b"C"]


def test_dictionary_copy_is_independent() -> None:
    original = PdfDictionary({"A": 1})
    copied = original.copy()
    copied[b"A"] = 2
    assert original.get("A") == PdfNumber(1)


def test_array_converts_values_and_appends() -> None:
    array = PdfArray([1, "two"])
    array.append(PdfBool(True))
    assert len(array) == 3
    assert isinstance(array.items[0], PdfNumber)
    assert isinstance(array.items[2], PdfBool)


def test_stream_updates_length() -> None:
    stream = PdfStream.of(b"abc", Type=PdfName(b"EmbeddedFile"))
    assert stream.dictionary.get("Length") == PdfNumber(3)
    stream.data = b"abcdef"
    # Direct assignment is not guarded; serialization is the authority.
    assert stream.dictionary.get("Length") == PdfNumber(3)


def test_stream_rejects_bad_types() -> None:
    with pytest.raises(TypeError):
        PdfStream(PdfName(b"NotADictionary"), b"data")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        PdfStream(PdfDictionary(), "not-bytes")  # type: ignore[arg-type]


def test_name_decodes_text() -> None:
    name = PdfName.from_text("Type")
    assert name.value == b"Type"
    assert name.as_text() == "Type"
