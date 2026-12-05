from __future__ import annotations

from dochazard.core.document import PdfDocument
from dochazard.core.serializer import StringEncoding
from dochazard.transforms.base import Transformation, TransformationManifest, TransformState

__all__ = ["MODULES"]

MODULES = (
    Transformation(
        manifest=TransformationManifest(
            id="name-encoding-hex",
            name="Hex-encoded names",
            description="Serializes every PDF name byte with #XX escapes.",
            level=1,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="Names remain semantically identical after decoding.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("encoding", "names"),
        ),
        document_transform=lambda document, state, seed: _set_name_encoding(state),
    ),
    Transformation(
        manifest=TransformationManifest(
            id="string-encoding-hex",
            name="Hexadecimal strings",
            description="Serializes all PDF strings using hexadecimal notation.",
            level=1,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="String byte values are preserved exactly.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("encoding", "strings"),
        ),
        document_transform=lambda document, state, seed: _set_string_encoding(state, "hex"),
    ),
    Transformation(
        manifest=TransformationManifest(
            id="string-encoding-literal",
            name="Literal strings",
            description="Serializes all PDF strings using literal parentheses notation.",
            level=1,
            phase="document",
            input_requirements="A structurally loadable classic-xref PDF.",
            output_guarantees="String byte values are preserved using PDF escapes.",
            semantic_equivalence_expected=True,
            validity_expected="valid",
            reversible=True,
            validation_requirements="Structural validation after serialization.",
            tags=("encoding", "strings"),
        ),
        document_transform=lambda document, state, seed: _set_string_encoding(state, "literal"),
    ),
)


def _set_name_encoding(state: TransformState) -> None:
    state.set_options(name_encoding="hex")


def _set_string_encoding(state: TransformState, encoding: StringEncoding) -> None:
    state.set_options(string_encoding=encoding)


def _unused(document: PdfDocument) -> None:
    del document
