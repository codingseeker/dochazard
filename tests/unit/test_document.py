"""Tests for xref construction and document serialization."""

from __future__ import annotations

from pathlib import Path

import pytest

from dochazard.core.document import PdfDocument, PdfDocumentError
from dochazard.core.objects import PdfDictionary, PdfName, PdfNumber, PdfReference, PdfString
from dochazard.core.parser import Parser, PdfParseError
from dochazard.core.xref import build_xref_table, find_startxref, parse_xref
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf
from dochazard.utils.filesystem import OutputExistsError


def test_minimal_document_xref_offsets_are_correct() -> None:
    data = generate_minimal_pdf(DocumentSpec(seed=7))
    start = find_startxref(data)
    assert data[start:].startswith(b"xref")
    table = parse_xref(data, start)
    assert table.size == 7
    assert set(table.in_use) == {1, 2, 3, 4, 5, 6}

    for number, entry in table.in_use.items():
        expected = f"{number} {entry.generation} obj".encode()
        assert data[entry.offset : entry.offset + len(expected)] == expected
        obj = Parser(data, entry.offset).parse_indirect_object()
        assert obj.object_number == number
        assert obj.generation == entry.generation


def test_minimal_document_is_deterministic() -> None:
    spec = DocumentSpec(seed=9, title="Stable")
    assert generate_minimal_pdf(spec) == generate_minimal_pdf(spec)


def test_seed_changes_document_bytes() -> None:
    first = generate_minimal_pdf(DocumentSpec(seed=1))
    second = generate_minimal_pdf(DocumentSpec(seed=2))
    assert first != second


def test_trailer_contains_root_info_and_identifier() -> None:
    data = generate_minimal_pdf()
    table = parse_xref(data)
    assert isinstance(table.trailer.get("Root"), PdfReference)
    assert isinstance(table.trailer.get("Info"), PdfReference)
    file_id = table.trailer.get("ID")
    assert file_id is not None
    assert len(file_id.items) == 2  # type: ignore[union-attr]
    assert file_id.items[0] == file_id.items[1]  # type: ignore[union-attr]


def test_document_requires_root() -> None:
    document = PdfDocument()
    with pytest.raises(PdfDocumentError):
        document.to_bytes()


def test_document_rejects_duplicate_object_numbers() -> None:
    document = PdfDocument()
    document.add_object(PdfNumber(1), number=1)
    with pytest.raises(PdfDocumentError):
        document.add_object(PdfNumber(2), number=1)


def test_document_supports_gaps_in_object_numbers() -> None:
    document = PdfDocument()
    document.add_object(PdfNumber(1), number=1)
    document.add_object(PdfNumber(3), number=3)
    catalog_ref = document.add_object(
        PdfDictionary({b"Type": PdfName(b"Catalog"), b"Pages": PdfReference(3)})
    )
    document.set_root(catalog_ref)
    data = document.to_bytes()
    table = parse_xref(data)
    assert table.entries[2].in_use is False
    assert table.entries[3].in_use is True


def test_document_set_root_requires_existing_object() -> None:
    document = PdfDocument()
    with pytest.raises(PdfDocumentError):
        document.set_root(PdfReference(99))


def test_document_reports_invalid_references() -> None:
    document = PdfDocument()
    root = document.add_object(
        PdfDictionary({b"Type": PdfName(b"Catalog"), b"Pages": PdfReference(99)})
    )
    document.set_root(root)
    invalid = document.invalid_references()
    assert len(invalid) == 1
    assert invalid[0].reference == PdfReference(99)


def test_document_rejects_reserved_trailer_keys() -> None:
    with pytest.raises(PdfDocumentError):
        PdfDocument(trailer_extra={"Root": PdfReference(1)})


def test_parse_xref_requires_exact_start_offset() -> None:
    data = generate_minimal_pdf()
    start = find_startxref(data)
    with pytest.raises(PdfParseError):
        parse_xref(data, start - 1)


def test_trailer_extra_keys_are_included() -> None:
    document = PdfDocument(trailer_extra={"DocHazardCampaign": PdfString(b"test")})
    root = document.add_object(PdfDictionary({b"Type": PdfName(b"Catalog")}))
    document.set_root(root)
    table = parse_xref(document.to_bytes())
    assert table.trailer.get("DocHazardCampaign") == PdfString(b"test")


def test_xref_table_free_entries() -> None:
    xref = build_xref_table({1: 10, 3: 40}, size=4)
    assert b"0000000010 00000 n" in xref
    assert b"0000000040 00000 n" in xref
    assert xref.count(b" f ") == 2
    # Object 0 points at the next free object (2), which ends the free list.
    assert b"0000000002 65535 f" in xref
    assert b"0000000000 65535 f" in xref


def test_xref_table_rejects_invalid_generation() -> None:
    with pytest.raises(ValueError):
        build_xref_table({1: 10}, size=2, generations={1: 70000})


def test_xref_table_rejects_out_of_range_object_number() -> None:
    with pytest.raises(ValueError):
        build_xref_table({5: 10}, size=3)


def test_write_refuses_overwrite(tmp_path: Path) -> None:
    document = PdfDocument()
    root = document.add_object(PdfDictionary({b"Type": PdfName(b"Catalog")}))
    document.set_root(root)
    path = tmp_path / "out.pdf"
    document.write(path)
    original = path.read_bytes()
    with pytest.raises(OutputExistsError):
        document.write(path)
    assert path.read_bytes() == original


def test_write_force_replaces(tmp_path: Path) -> None:
    document = PdfDocument()
    root = document.add_object(PdfDictionary({b"Type": PdfName(b"Catalog")}))
    document.set_root(root)
    path = tmp_path / "out.pdf"
    path.write_bytes(b"old")
    document.write(path, force=True)
    assert path.read_bytes().startswith(b"%PDF-")
