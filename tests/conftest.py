"""Shared test fixtures."""

from __future__ import annotations

from pathlib import Path

import pytest

from dochazard.generators.base import DocumentSpec, generate_minimal_pdf


@pytest.fixture
def minimal_spec() -> DocumentSpec:
    return DocumentSpec(seed=1234, title="Fixture PDF", text="Fixture body")


@pytest.fixture
def minimal_pdf_bytes(minimal_spec: DocumentSpec) -> bytes:
    return generate_minimal_pdf(minimal_spec)


@pytest.fixture
def minimal_pdf_path(tmp_path: Path, minimal_pdf_bytes: bytes) -> Path:
    path = tmp_path / "fixture.pdf"
    path.write_bytes(minimal_pdf_bytes)
    return path
