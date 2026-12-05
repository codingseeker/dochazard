"""Stream construction helpers."""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from dochazard.core.objects import PdfDictionary, PdfStream, PdfString
from dochazard.core.serializer import encode_name, serialize_object

__all__ = ["stream_from_bytes", "text_content_stream"]


def stream_from_bytes(
    data: bytes,
    *,
    entries: Mapping[str | bytes, object] | None = None,
) -> PdfStream:
    """Create a stream from raw bytes without applying filters."""

    dictionary = PdfDictionary()
    for key, value in (entries or {}).items():
        dictionary[key] = value
    return PdfStream(dictionary, bytes(data))


def text_content_stream(
    lines: Sequence[str],
    *,
    font_name: str = "F1",
    font_size: int = 14,
    leading: int = 22,
    x: int = 72,
    y: int = 720,
) -> PdfStream:
    """Build a simple text content stream using a Type 1 font.

    Each line is serialized as a PDF literal string, so parentheses,
    backslashes and non-ASCII bytes are escaped correctly.
    """

    if not lines:
        lines = [""]
    if font_size <= 0:
        raise ValueError("font_size must be positive")

    parts: list[bytes] = [
        b"BT",
        b"/"
        + encode_name(font_name.encode("ascii"))
        + b" "
        + str(font_size).encode("ascii")
        + b" Tf",
        f"{x} {y} Td".encode("ascii"),
    ]
    for index, line in enumerate(lines):
        if index:
            parts.append(f"0 -{leading} Td".encode("ascii"))
        parts.append(serialize_object(PdfString.from_text(line)) + b" Tj")
    parts.append(b"ET")

    return stream_from_bytes(b"\n".join(parts) + b"\n")
