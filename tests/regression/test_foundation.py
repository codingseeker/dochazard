"""Regression tests for the v0.1 foundation contract."""

from __future__ import annotations

from dochazard.core.validation import validate_pdf_bytes
from dochazard.core.xref import find_startxref, parse_xref
from dochazard.generators.base import DocumentSpec, generate_minimal_pdf


def test_foundation_document_header_and_trailer() -> None:
    data = generate_minimal_pdf(DocumentSpec(seed=0))
    assert data.startswith(b"%PDF-1.7\n")
    assert data.endswith(b"%%EOF\n")
    assert b"startxref" in data
    assert validate_pdf_bytes(data).valid


def test_foundation_xref_is_classic() -> None:
    data = generate_minimal_pdf(DocumentSpec(seed=0))
    table = parse_xref(data)
    assert set(table.in_use) == {1, 2, 3, 4, 5, 6}
    assert table.start_offset == find_startxref(data)


def test_foundation_seed_affects_metadata_only() -> None:
    first = generate_minimal_pdf(DocumentSpec(seed=1))
    second = generate_minimal_pdf(DocumentSpec(seed=2))
    assert b"/DocHazardSeed (1)" in first
    assert b"/DocHazardSeed (2)" in second
    assert first != second
