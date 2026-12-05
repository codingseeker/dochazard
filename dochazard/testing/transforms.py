from __future__ import annotations

import io
import struct
import tarfile
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass

__all__ = [
    "FORMAT_TRANSFORMS",
    "FormatTransform",
    "TransformError",
    "apply_format_transform",
    "transform_ids",
    "transforms_for_format",
]


class TransformError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class FormatTransform:
    transform_id: str
    format_id: str
    description: str
    apply: Callable[[bytes, int], bytes]
    expected_findings: tuple[str, ...] = ()
    preserves_detection: bool = True

    def __post_init__(self) -> None:
        if not self.transform_id:
            raise ValueError("format transforms need an id")
        if not self.format_id:
            raise ValueError("format transforms need a format id")
        if not callable(self.apply):
            raise TypeError("format transform apply must be callable")

    def to_dict(self) -> dict[str, object]:
        return {
            "transform_id": self.transform_id,
            "format_id": self.format_id,
            "description": self.description,
            "expected_findings": list(self.expected_findings),
            "preserves_detection": self.preserves_detection,
        }


def _chunk(chunk_type: bytes, payload: bytes) -> bytes:
    checksum = zlib.crc32(chunk_type + payload) & 0xFFFFFFFF
    return struct.pack(">I", len(payload)) + chunk_type + payload + struct.pack(">I", checksum)


def _png_add_text(data: bytes, seed: int) -> bytes:
    marker = b"IEND"
    index = data.find(marker)
    if index < 4:
        return data
    chunk = _chunk(b"tEXt", b"Comment\x00transform-" + str(seed).encode("ascii"))
    return data[: index - 4] + chunk + data[index - 4 :]


def _jpeg_add_comment(data: bytes, seed: int) -> bytes:
    if not data.startswith(b"\xff\xd8"):
        return data
    payload = b"transform-" + str(seed).encode("ascii")
    segment = b"\xff\xfe" + struct.pack(">H", len(payload) + 2) + payload
    return data[:2] + segment + data[2:]


def _gif_add_comment(data: bytes, seed: int) -> bytes:
    if not data.startswith((b"GIF87a", b"GIF89a")) or len(data) < 13:
        return data
    packed = data[10]
    table_size = 3 * (2 ** ((packed & 0x07) + 1)) if packed & 0x80 else 0
    offset = 13 + table_size
    payload = b"transform-" + str(seed).encode("ascii")
    block = b"\x21\xfe" + bytes([len(payload)]) + payload + b"\x00"
    return data[:offset] + block + data[offset:]


def _webp_add_junk(data: bytes, seed: int) -> bytes:
    if not data.startswith(b"RIFF") or len(data) < 12 or data[8:12] != b"WEBP":
        return data
    payload = b"transform-" + str(seed).encode("ascii")
    chunk = b"JUNK" + struct.pack("<I", len(payload)) + payload
    if len(payload) % 2:
        chunk += b"\x00"
    size = struct.unpack("<I", data[4:8])[0] + len(chunk)
    return b"RIFF" + struct.pack("<I", size) + data[8:] + chunk


def _html_add_link(data: bytes, seed: int) -> bytes:
    snippet = (
        b"<a href='https://example.invalid/transform-" + str(seed).encode("ascii") + b"'>x</a>"
    )
    marker = b"</body>"
    return data.replace(marker, snippet + marker, 1) if marker in data else data + snippet


def _svg_add_link(data: bytes, seed: int) -> bytes:
    snippet = (
        b"<image href='https://example.invalid/transform-" + str(seed).encode("ascii") + b"'/>"
    )
    marker = b"</svg>"
    return data.replace(marker, snippet + marker, 1) if marker in data else data + snippet


def _xml_add_comment(data: bytes, seed: int) -> bytes:
    snippet = b"<!-- transform-" + str(seed).encode("ascii") + b" -->"
    marker = b"?>"
    if marker in data:
        return data.replace(marker, marker + snippet, 1)
    return snippet + data


def _markdown_add_link(data: bytes, seed: int) -> bytes:
    return data + b"\n[transform](https://example.invalid/" + str(seed).encode("ascii") + b")\n"


def _rtf_add_object(data: bytes, seed: int) -> bytes:
    snippet = b"{\\object\\objemb{\\*\\objclass Word.Document}}"
    marker = b"{\\rtf1"
    if data.startswith(marker):
        return marker + b"\\ansi" + snippet + data[len(marker) :]
    return data + snippet


def _text_add_line(data: bytes, seed: int) -> bytes:
    return data + b"\ntransform-" + str(seed).encode("ascii") + b"\n"


def _pdf_append(data: bytes, seed: int) -> bytes:
    return data + b"\n% DocHazard transform " + str(seed).encode("ascii") + b"\n"


def _rewrite_zip(data: bytes, extra: tuple[tuple[str, bytes], ...]) -> bytes:
    buffer = io.BytesIO()
    with (
        zipfile.ZipFile(io.BytesIO(data), "r") as source,
        zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as target,
    ):
        for info in source.infolist():
            if info.is_dir():
                target.writestr(info.filename, b"")
            else:
                target.writestr(info.filename, source.read(info.filename))
        for name, payload in extra:
            target.writestr(name, payload)
    return buffer.getvalue()


def _zip_add_marker(data: bytes, seed: int) -> bytes:
    return _rewrite_zip(data, (("transform-" + str(seed) + ".txt", b"marker"),))


def _gzip_append(data: bytes, seed: int) -> bytes:
    return data + b"transform-" + str(seed).encode("ascii")


def _tar_add_marker(data: bytes, seed: int) -> bytes:
    buffer = io.BytesIO(data)
    with tarfile.open(fileobj=buffer, mode="a", format=tarfile.USTAR_FORMAT) as archive:
        payload = b"transform-" + str(seed).encode("ascii")
        info = tarfile.TarInfo("transform.txt")
        info.size = len(payload)
        info.mode = 0o644
        archive.addfile(info, io.BytesIO(payload))
    return buffer.getvalue()


FORMAT_TRANSFORMS: tuple[FormatTransform, ...] = (
    FormatTransform("png-text-chunk", "png", "insert a text chunk before IEND", _png_add_text),
    FormatTransform("jpeg-comment", "jpeg", "insert a comment segment", _jpeg_add_comment),
    FormatTransform("gif-comment", "gif", "insert a comment extension", _gif_add_comment),
    FormatTransform("webp-junk-chunk", "webp", "insert an unknown RIFF chunk", _webp_add_junk),
    FormatTransform("html-add-link", "html", "insert an external link", _html_add_link),
    FormatTransform("svg-add-image", "svg", "insert an external image reference", _svg_add_link),
    FormatTransform("xml-add-comment", "xml", "insert an XML comment", _xml_add_comment),
    FormatTransform("markdown-add-link", "markdown", "append an external link", _markdown_add_link),
    FormatTransform("rtf-add-object", "rtf", "insert an embedded object", _rtf_add_object),
    FormatTransform("text-add-line", "txt", "append a text line", _text_add_line),
    FormatTransform("pdf-append-comment", "pdf", "append a PDF comment line", _pdf_append),
    FormatTransform("zip-add-marker", "docx", "add a marker member", _zip_add_marker),
    FormatTransform("zip-add-marker", "pptx", "add a marker member", _zip_add_marker),
    FormatTransform("zip-add-marker", "xlsx", "add a marker member", _zip_add_marker),
    FormatTransform("zip-add-marker", "odt", "add a marker member", _zip_add_marker),
    FormatTransform("zip-add-marker", "ods", "add a marker member", _zip_add_marker),
    FormatTransform("zip-add-marker", "odp", "add a marker member", _zip_add_marker),
    FormatTransform("zip-add-marker", "epub", "add a marker member", _zip_add_marker),
    FormatTransform("gzip-append-data", "gzip", "append data after a GZIP member", _gzip_append),
    FormatTransform("tar-add-marker", "tar", "append a TAR member", _tar_add_marker),
)

_BY_KEY = {
    (transform.transform_id, transform.format_id): transform for transform in FORMAT_TRANSFORMS
}


def transform_ids(format_id: str | None = None) -> tuple[str, ...]:
    if format_id is None:
        return tuple(sorted({transform.transform_id for transform in FORMAT_TRANSFORMS}))
    return tuple(
        sorted(
            {
                transform.transform_id
                for transform in FORMAT_TRANSFORMS
                if transform.format_id == format_id
            }
        )
    )


def transforms_for_format(format_id: str) -> tuple[FormatTransform, ...]:
    return tuple(transform for transform in FORMAT_TRANSFORMS if transform.format_id == format_id)


def apply_format_transform(
    data: bytes,
    transform_id: str,
    *,
    format_id: str | None = None,
    seed: int = 0,
) -> bytes:
    if not isinstance(data, (bytes, bytearray)):
        raise TypeError("data must be bytes")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed < 0:
        raise ValueError("seed must be a non-negative integer")
    transform = _BY_KEY.get((transform_id, format_id)) if format_id is not None else None
    if transform is None and format_id is not None:
        transform = _BY_KEY.get((transform_id, "*"))
    if transform is None:
        matches = [item for item in FORMAT_TRANSFORMS if item.transform_id == transform_id]
        if len(matches) != 1:
            raise TransformError(f"unknown or ambiguous format transform: {transform_id}")
        transform = matches[0]
    return transform.apply(bytes(data), seed)
