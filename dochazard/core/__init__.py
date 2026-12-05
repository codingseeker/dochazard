"""Core PDF object, serialization and validation primitives."""

from __future__ import annotations

from dochazard.core.document import PdfDocument, PdfDocumentError
from dochazard.core.objects import (
    IndirectObject,
    PdfArray,
    PdfBool,
    PdfDictionary,
    PdfName,
    PdfNull,
    PdfNumber,
    PdfObject,
    PdfReference,
    PdfStream,
    PdfString,
    to_pdf,
)
from dochazard.core.serializer import serialize_indirect_object, serialize_object
from dochazard.core.validation import (
    ValidationIssue,
    ValidationResult,
    validate_pdf_bytes,
    validate_pdf_file,
)

__all__ = [
    "IndirectObject",
    "PdfArray",
    "PdfBool",
    "PdfDictionary",
    "PdfDocument",
    "PdfDocumentError",
    "PdfName",
    "PdfNull",
    "PdfNumber",
    "PdfObject",
    "PdfReference",
    "PdfStream",
    "PdfString",
    "ValidationIssue",
    "ValidationResult",
    "serialize_indirect_object",
    "serialize_object",
    "to_pdf",
    "validate_pdf_bytes",
    "validate_pdf_file",
]
