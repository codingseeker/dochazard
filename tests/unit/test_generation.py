"""Tests for the foundation document generator."""

from __future__ import annotations

from pathlib import Path

import pytest

from dochazard.core.validation import validate_pdf_bytes
from dochazard.generators.base import (
    DocumentSpec,
    build_minimal_document,
    generate_minimal_pdf,
    write_minimal_pdf,
)


def test_generated_document_is_valid() -> None:
    result = validate_pdf_bytes(generate_minimal_pdf(DocumentSpec(seed=5)))
    assert result.valid


def test_generated_document_has_expected_objects() -> None:
    document = build_minimal_document(DocumentSpec(seed=5))
    assert len(document) == 6
    data = document.to_bytes()
    assert b"/Type /Catalog" in data
    assert b"/Type /Pages" in data
    assert b"/Type /Page" in data
    assert b"/BaseFont /Helvetica" in data


def test_title_and_text_are_present() -> None:
    spec = DocumentSpec(title="Hello (PDF)", text="Body \\ text", seed=1)
    data = generate_minimal_pdf(spec)
    assert b"Hello \\(PDF\\)" in data
    assert b"Body \\\\ text" in data


def test_multiline_text() -> None:
    data = generate_minimal_pdf(DocumentSpec(text="one\ntwo\nthree"))
    assert b"(one) Tj" in data
    assert b"(two) Tj" in data
    assert b"(three) Tj" in data


def test_document_is_reproducible_across_instances() -> None:
    assert generate_minimal_pdf(DocumentSpec(seed=77)) == generate_minimal_pdf(
        DocumentSpec(seed=77)
    )


def test_seed_is_recorded_in_metadata() -> None:
    data = generate_minimal_pdf(DocumentSpec(seed=31))
    assert b"/DocHazardSeed (31)" in data


def test_invalid_seed_rejected() -> None:
    with pytest.raises(ValueError):
        DocumentSpec(seed=-1)


def test_write_minimal_pdf(tmp_path: Path) -> None:
    path = write_minimal_pdf(tmp_path / "out.pdf", DocumentSpec(seed=2))
    assert path.read_bytes() == generate_minimal_pdf(DocumentSpec(seed=2))
    assert validate_pdf_bytes(path.read_bytes()).valid


def test_page_parent_is_set() -> None:
    data = build_minimal_document().to_bytes()
    page_offset = data.find(b"/Type /Page")
    assert page_offset > 0
    assert b"/Parent 4 0 R" in data
