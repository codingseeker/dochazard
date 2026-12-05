"""Integration test for generation, validation and optional external tools."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from dochazard.core.validation import validate_pdf_file
from dochazard.generators.base import DocumentSpec, write_minimal_pdf


@pytest.mark.integration
def test_generated_document_roundtrip(tmp_path: Path) -> None:
    path = write_minimal_pdf(tmp_path / "artifact.pdf", DocumentSpec(seed=42))
    result = validate_pdf_file(path)
    assert result.valid
    assert result.sha256
    assert path.read_bytes().startswith(b"%PDF-1.7")


@pytest.mark.integration
def test_optional_pdfinfo_accepts_document(tmp_path: Path) -> None:
    pdfinfo = shutil.which("pdfinfo")
    if pdfinfo is None:
        pytest.skip("pdfinfo is not installed")
    path = write_minimal_pdf(tmp_path / "artifact.pdf", DocumentSpec(seed=42))
    completed = subprocess.run(
        [pdfinfo, str(path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=10,
    )
    assert completed.returncode == 0, completed.stderr
    assert "Pages:           1" in completed.stdout
