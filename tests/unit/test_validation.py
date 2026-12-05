"""Tests for structural PDF validation."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from dochazard.core.document import PdfDocument
from dochazard.core.objects import PdfDictionary, PdfName, PdfReference
from dochazard.core.validation import validate_pdf_bytes, validate_pdf_file
from dochazard.core.xref import find_startxref, parse_xref
from dochazard.generators.base import generate_minimal_pdf


def test_valid_minimal_document() -> None:
    data = generate_minimal_pdf()
    result = validate_pdf_bytes(data)
    assert result.valid
    assert result.version == "1.7"
    assert result.object_count == 6
    assert not result.errors
    assert result.sha256


def test_invalid_header() -> None:
    result = validate_pdf_bytes(b"not a pdf")
    assert not result.valid
    assert any(issue.code == "invalid-header" for issue in result.errors)


def test_missing_eof_marker() -> None:
    data = generate_minimal_pdf().replace(b"%%EOF\n", b"")
    result = validate_pdf_bytes(data)
    assert not result.valid
    assert any(issue.code == "missing-eof" for issue in result.errors)


def test_bad_startxref() -> None:
    data = generate_minimal_pdf()
    data = data[: data.rfind(b"startxref\n")] + b"startxref\n999999999\n%%EOF\n"
    result = validate_pdf_bytes(data)
    assert not result.valid
    assert any(issue.code == "xref-parse-error" for issue in result.errors)


def test_bad_xref_object_offset() -> None:
    data = generate_minimal_pdf()
    table = parse_xref(data)
    start = find_startxref(data)
    old_offset = f"{table.entries[1].offset:010d}".encode()
    mutated = data[:start] + data[start:].replace(old_offset, b"0000000000", 1)
    result = validate_pdf_bytes(mutated)
    assert not result.valid
    assert any(issue.code == "object-parse-error" for issue in result.errors)


def test_bad_xref_generation_is_reported() -> None:
    data = generate_minimal_pdf()
    start = find_startxref(data)
    mutated = data[:start] + data[start:].replace(b"0000000015 00000 n", b"0000000015 99999 n", 1)
    result = validate_pdf_bytes(mutated)
    assert not result.valid
    assert any(issue.code == "xref-parse-error" for issue in result.errors)


def test_invalid_reference_is_reported() -> None:
    document = PdfDocument()
    catalog = document.add_object(
        PdfDictionary({b"Type": PdfName(b"Catalog"), b"Pages": PdfReference(99)})
    )
    document.set_root(catalog)
    result = validate_pdf_bytes(document.to_bytes())
    assert not result.valid
    assert any(issue.code == "invalid-reference" for issue in result.errors)


def test_stream_length_mismatch_is_reported() -> None:
    data = generate_minimal_pdf()
    mutated = re.sub(
        rb"/Length (\d+)",
        lambda match: b"/Length " + str(int(match.group(1)) + 1).encode(),
        data,
        count=1,
    )
    result = validate_pdf_bytes(mutated)
    assert not result.valid
    assert any(issue.code == "object-parse-error" for issue in result.errors)


def test_object_number_mismatch_is_reported() -> None:
    data = generate_minimal_pdf()
    mutated = data.replace(b"1 0 obj", b"7 0 obj", 1)
    result = validate_pdf_bytes(mutated)
    assert not result.valid
    assert any(issue.code == "object-number-mismatch" for issue in result.errors)


def test_missing_root_is_reported() -> None:
    data = generate_minimal_pdf().replace(b"/Root 5 0 R", b"/Rxxx 5 0 R", 1)
    result = validate_pdf_bytes(data)
    assert not result.valid
    assert any(issue.code == "trailer-missing-root" for issue in result.errors)


def test_missing_binary_comment_is_only_a_warning() -> None:
    data = generate_minimal_pdf().replace(b"%\xe2\xe3\xcf\xd3\n", b"      ", 1)
    result = validate_pdf_bytes(data)
    assert result.valid
    assert any(issue.code == "missing-binary-comment" for issue in result.warnings)


def test_size_limit() -> None:
    result = validate_pdf_bytes(generate_minimal_pdf(), max_bytes=1)
    assert not result.valid
    assert any(issue.code == "file-too-large" for issue in result.errors)


def test_validate_file(minimal_pdf_path: Path) -> None:
    result = validate_pdf_file(minimal_pdf_path)
    assert result.valid
    assert result.path == str(minimal_pdf_path)


def test_validate_file_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        validate_pdf_file(tmp_path / "missing.pdf")


def test_validate_file_directory(tmp_path: Path) -> None:
    with pytest.raises(IsADirectoryError):
        validate_pdf_file(tmp_path)


def test_validation_result_to_dict() -> None:
    result = validate_pdf_bytes(generate_minimal_pdf())
    payload = result.to_dict()
    assert payload["valid"] is True
    assert payload["object_count"] == 6
    assert payload["error_count"] == 0


def test_object_zero_in_use_warning() -> None:
    data = generate_minimal_pdf()
    start = find_startxref(data)
    mutated = data[:start] + data[start:].replace(b"0000000000 65535 f", b"0000000000 65535 n", 1)
    result = validate_pdf_bytes(mutated)
    assert any(issue.code == "xref-object-zero-in-use" for issue in result.warnings)
