"""PDF document generators."""

from __future__ import annotations

from dochazard.generators.base import (
    DocumentSpec,
    build_minimal_document,
    generate_minimal_pdf,
    write_minimal_pdf,
)

__all__ = [
    "DocumentSpec",
    "build_minimal_document",
    "generate_minimal_pdf",
    "write_minimal_pdf",
]
