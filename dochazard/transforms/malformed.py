from __future__ import annotations

import re

from dochazard.core.document import PdfDocument
from dochazard.core.objects import (
    PdfDictionary,
    PdfReference,
    PdfString,
)
from dochazard.transforms.base import Transformation, TransformationManifest, TransformState

__all__ = ["MODULES"]


def _catalog(document: PdfDocument) -> PdfDictionary | None:
    if document.root is None:
        return None
    value = document.object(document.root).value
    return value if isinstance(value, PdfDictionary) else None


def _corrupt_reference(
    document: PdfDocument,
    state: TransformState,
    seed: int,
) -> None:
    del state, seed
    catalog = _catalog(document)
    if catalog is not None:
        catalog[b"Pages"] = PdfReference(9999, 0)


def _corrupt_page_tree(
    document: PdfDocument,
    state: TransformState,
    seed: int,
) -> None:
    del state, seed
    catalog = _catalog(document)
    if catalog is None:
        return
    pages_reference = catalog.get("Pages")
    if not isinstance(pages_reference, PdfReference):
        return
    pages = document.object(pages_reference).value
    if isinstance(pages, PdfDictionary):
        pages.entries.pop(b"Kids", None)


def _corrupt_dictionary(
    document: PdfDocument,
    state: TransformState,
    seed: int,
) -> None:
    del state, seed
    if document.root is not None:
        document.replace_object(document.root, PdfString.from_text("not-a-dictionary"))


def _corrupt_metadata(
    document: PdfDocument,
    state: TransformState,
    seed: int,
) -> None:
    del state, seed
    if document.info is not None:
        document.replace_object(document.info, PdfString.from_text("not-a-dictionary"))


def _truncate(data: bytes, seed: int) -> bytes:
    del seed
    marker = data.rfind(b"startxref")
    if marker <= 0:
        return data[: len(data) // 2]
    return data[:marker]


def _corrupt_xref_offset(data: bytes, seed: int) -> bytes:
    del seed
    pattern = re.compile(rb"(?m)^(\d{10}) (\d{5}) n ")
    return pattern.sub(b"0000000001 \\2 n ", data, count=1)


def _corrupt_stream_length(data: bytes, seed: int) -> bytes:
    del seed
    pattern = re.compile(rb"/(?:Length|#4C#65#6E#67#74#68) (\d+)")

    def replace(match: re.Match[bytes]) -> bytes:
        value = int(match.group(1)) + 7
        return b"/Length " + str(value).encode("ascii")

    return pattern.sub(replace, data, count=1)


def _remove_root(data: bytes, seed: int) -> bytes:
    del seed
    index = data.rfind(b"/Root")
    if index == -1:
        return data
    return data[:index] + b"/R00t" + data[index + len(b"/Root") :]


MODULES = (
    Transformation(
        manifest=TransformationManifest(
            id="malformed-reference",
            name="Invalid object reference",
            description="Rewrites the catalog /Pages reference to a non-existent object.",
            level=4,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="The document is intentionally invalid but syntactically serializable.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report an unresolved reference.",
            tags=("malformed", "references"),
        ),
        document_transform=_corrupt_reference,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="malformed-page-tree",
            name="Invalid page tree",
            description="Removes the /Kids array from the page tree root.",
            level=4,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="The document is intentionally invalid but syntactically serializable.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report a missing page-tree /Kids array.",
            tags=("malformed", "page-tree"),
        ),
        document_transform=_corrupt_page_tree,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="malformed-dictionary",
            name="Invalid root dictionary",
            description="Replaces the catalog object with a PDF string.",
            level=4,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="The document is intentionally invalid but syntactically serializable.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report a non-dictionary /Root.",
            tags=("malformed", "dictionaries"),
        ),
        document_transform=_corrupt_dictionary,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="malformed-metadata",
            name="Invalid metadata object",
            description="Replaces the trailer /Info object with a PDF string.",
            level=4,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF with /Info.",
            output_guarantees="The document is intentionally invalid but syntactically serializable.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report a non-dictionary /Info.",
            tags=("malformed", "metadata"),
        ),
        document_transform=_corrupt_metadata,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="truncate-document",
            name="Truncated document",
            description="Removes the cross-reference table, trailer and EOF marker.",
            level=4,
            phase="bytes",
            input_requirements="A structurally valid classic-xref PDF.",
            output_guarantees="The document is intentionally truncated.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report a missing startxref or xref table.",
            tags=("malformed", "truncation"),
        ),
        byte_transform=_truncate,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="malformed-xref-offset",
            name="Incorrect xref offset",
            description="Rewrites the first in-use xref offset to point at byte 1.",
            level=4,
            phase="bytes",
            input_requirements="A structurally valid classic-xref PDF.",
            output_guarantees="The document is intentionally invalid.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report an object parsing or offset failure.",
            tags=("malformed", "xref"),
        ),
        byte_transform=_corrupt_xref_offset,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="malformed-stream-length",
            name="Inconsistent stream length",
            description="Increases the first stream /Length value by seven bytes.",
            level=4,
            phase="bytes",
            input_requirements="A structurally valid PDF with an uncompressed stream.",
            output_guarantees="The document is intentionally invalid.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report a stream parsing failure.",
            tags=("malformed", "streams"),
        ),
        byte_transform=_corrupt_stream_length,
    ),
    Transformation(
        manifest=TransformationManifest(
            id="remove-root",
            name="Missing trailer root",
            description="Renames the trailer /Root key so the document has no catalog reference.",
            level=4,
            phase="bytes",
            input_requirements="A structurally valid classic-xref PDF.",
            output_guarantees="The document is intentionally invalid.",
            semantic_equivalence_expected=False,
            validity_expected="invalid",
            reversible=False,
            validation_requirements="Validation must report a missing trailer /Root.",
            tags=("malformed", "trailer"),
        ),
        byte_transform=_remove_root,
    ),
)
