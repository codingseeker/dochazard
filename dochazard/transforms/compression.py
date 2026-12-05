from __future__ import annotations

import zlib

from dochazard.core.document import PdfDocument
from dochazard.core.objects import PdfName, PdfNumber, PdfStream
from dochazard.transforms.base import Transformation, TransformationManifest, TransformState

__all__ = ["MODULES"]


def _compress(document: PdfDocument, state: TransformState, seed: int) -> None:
    del state, seed
    for obj in document.objects.values():
        stream = obj.value
        if not isinstance(stream, PdfStream):
            continue
        if stream.dictionary.get("Filter") is not None:
            continue
        compressed = zlib.compress(stream.data, level=9)
        stream.data = compressed
        stream.dictionary[b"Filter"] = PdfName(b"FlateDecode")
        stream.dictionary[b"Length"] = PdfNumber(len(compressed))


MODULES = (
    Transformation(
        manifest=TransformationManifest(
            id="flate-compression",
            name="Flate stream compression",
            description="Compresses uncompressed streams with zlib and adds /FlateDecode.",
            level=3,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="Unfiltered stream bytes are preserved after Flate decoding.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation and stream length checks.",
            tags=("compression", "streams"),
        ),
        document_transform=_compress,
    ),
)
