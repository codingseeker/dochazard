"""Foundation PDF generators.

Version 0.1 ships one generator: a deterministic, valid one-page document used
by the CLI and the test suite.  Security test modules arrive in later phases.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from dochazard import __version__
from dochazard.core.document import PdfDocument
from dochazard.core.objects import PdfArray, PdfDictionary, PdfName, PdfNumber, PdfString
from dochazard.core.streams import text_content_stream

__all__ = [
    "DocumentSpec",
    "build_minimal_document",
    "generate_minimal_pdf",
    "write_minimal_pdf",
]


@dataclass(frozen=True, slots=True)
class DocumentSpec:
    """Inputs for the foundation document generator."""

    title: str = "DocHazard Minimal PDF"
    text: str = "DocHazard 0.1 foundation: a valid, deterministic PDF."
    author: str = "DocHazard"
    subject: str = "PDF security testing foundation"
    seed: int = 0
    version: str = "1.7"

    def __post_init__(self) -> None:
        if isinstance(self.seed, bool) or not isinstance(self.seed, int) or self.seed < 0:
            raise ValueError("seed must be a non-negative integer")
        for name in ("title", "text", "author", "subject"):
            if not isinstance(getattr(self, name), str):
                raise TypeError(f"{name} must be a string")


def build_minimal_document(spec: DocumentSpec | None = None) -> PdfDocument:
    """Construct a valid one-page PDF document."""

    spec = spec or DocumentSpec()

    document = PdfDocument(version=spec.version)

    lines = [spec.title]
    if spec.text:
        lines.extend(spec.text.splitlines())
    content = text_content_stream(lines)
    content_ref = document.add_object(content)

    font = PdfDictionary(
        {
            b"Type": PdfName(b"Font"),
            b"Subtype": PdfName(b"Type1"),
            b"BaseFont": PdfName(b"Helvetica"),
            b"Encoding": PdfName(b"WinAnsiEncoding"),
        }
    )
    font_ref = document.add_object(font)

    page = PdfDictionary(
        {
            b"Type": PdfName(b"Page"),
            b"MediaBox": PdfArray([PdfNumber(0), PdfNumber(0), PdfNumber(612), PdfNumber(792)]),
            b"Resources": PdfDictionary(
                {
                    b"Font": PdfDictionary({b"F1": font_ref}),
                }
            ),
            b"Contents": content_ref,
        }
    )
    page_ref = document.add_object(page)

    pages = PdfDictionary(
        {
            b"Type": PdfName(b"Pages"),
            b"Kids": PdfArray([page_ref]),
            b"Count": PdfNumber(1),
        }
    )
    pages_ref = document.add_object(pages)

    catalog = PdfDictionary(
        {
            b"Type": PdfName(b"Catalog"),
            b"Pages": pages_ref,
        }
    )
    catalog_ref = document.add_object(catalog)

    info = PdfDictionary(
        {
            b"Title": PdfString.from_text(spec.title),
            b"Author": PdfString.from_text(spec.author),
            b"Subject": PdfString.from_text(spec.subject),
            b"Creator": PdfString.from_text(f"DocHazard {__version__}"),
            b"Producer": PdfString.from_text(f"DocHazard {__version__}"),
            b"DocHazardSeed": PdfString.from_text(str(spec.seed)),
            b"DocHazardVersion": PdfString.from_text(__version__),
        }
    )
    info_ref = document.add_object(info)

    # The page's parent is set after the tree object exists, without changing
    # the reference or introducing a forward-reference problem for readers.
    page[b"Parent"] = pages_ref

    document.set_root(catalog_ref)
    document.set_info(info_ref)
    return document


def generate_minimal_pdf(spec: DocumentSpec | None = None) -> bytes:
    """Generate the foundation PDF as bytes."""

    return build_minimal_document(spec).to_bytes()


def write_minimal_pdf(
    path: str | Path,
    spec: DocumentSpec | None = None,
    *,
    force: bool = False,
    max_bytes: int | None = None,
) -> Path:
    """Generate and write the foundation PDF."""

    return build_minimal_document(spec).write(path, force=force, max_bytes=max_bytes)
